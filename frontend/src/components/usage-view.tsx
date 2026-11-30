"use client"

import * as React from "react"
import Link from "next/link"
import { AlertTriangle, BarChart3, Pause, Play, SlidersHorizontal } from "lucide-react"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { EmptyState } from "@/components/ui/empty-state"
import { Input } from "@/components/ui/input"
import {
  Modal,
  ModalClose,
  ModalContent,
  ModalDescription,
  ModalFooter,
  ModalHeader,
  ModalTitle,
} from "@/components/ui/modal"
import { Skeleton } from "@/components/ui/skeleton"
import { useToast } from "@/components/ui/toast"
import { useWorkspace } from "@/components/app-shell"
import { apiFetch } from "@/lib/api-client"

export interface UsageBreakdownItem {
  agent_id?: string | null
  name: string
  spend_usd: number
  tokens: number
  total_runs?: number
  succeeded_runs?: number
  failed_runs?: number
  success_rate?: number | null
}

export interface UsageData {
  global_paused: boolean
  month_spend_usd: number
  spend_cap_usd: number
  month_tokens: number
  max_steps_per_run: number
  by_agent: UsageBreakdownItem[]
  by_model: UsageBreakdownItem[]
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? ""

function UsageBarList({
  items,
  metric,
}: {
  items: UsageBreakdownItem[]
  metric: "spend" | "tokens"
}) {
  if (items.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">No usage recorded yet.</p>
    )
  }
  const maxVal = Math.max(
    ...items.map((i) => (metric === "spend" ? i.spend_usd : i.tokens)),
    1
  )
  return (
    <div className="flex flex-col gap-3">
      {items.map((item) => {
        const value = metric === "spend" ? item.spend_usd : item.tokens
        const pct = Math.min(100, Math.round((value / maxVal) * 100))
        return (
          <div key={item.name} className="flex flex-col gap-1">
            <div className="flex items-center justify-between text-xs">
              <span className="truncate font-medium">{item.name}</span>
              <span className="tabular-nums text-muted-foreground">
                {metric === "spend"
                  ? `$${item.spend_usd.toFixed(4)}`
                  : `${item.tokens.toLocaleString()} tokens`}
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-surface-subtle">
              <div
                className="h-full rounded-full bg-primary transition-all"
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
        )
      })}
    </div>
  )
}

export function UsageView() {
  const { toast } = useToast()
  const { role } = useWorkspace()
  const isOwner = role === "owner"

  const [loading, setLoading] = React.useState(Boolean(API_BASE_URL))
  const [error, setError] = React.useState<string | null>(
    API_BASE_URL ? null : "Backend API URL is not configured."
  )
  const [usage, setUsage] = React.useState<UsageData | null>(null)
  const [busy, setBusy] = React.useState(false)

  const [limitsOpen, setLimitsOpen] = React.useState(false)
  const [capInput, setCapInput] = React.useState("")
  const [maxStepsInput, setMaxStepsInput] = React.useState("")

  const fetchUsage = React.useCallback(async () => {
    if (!API_BASE_URL) {
      setError("Backend API URL is not configured.")
      setLoading(false)
      return
    }
    try {
      const res = await apiFetch("/usage")
      if (!res.ok) {
        setError("Could not load usage data from the API.")
        return
      }
      const data = (await res.json()) as UsageData
      setUsage(data)
      setError(null)
    } catch {
      setError("Unable to reach the backend API.")
    } finally {
      setLoading(false)
    }
  }, [])

  React.useEffect(() => {
    if (!API_BASE_URL) return
    let active = true
    async function init() {
      await fetchUsage()
      if (!active) return
    }
    void init()
    return () => {
      active = false
    }
  }, [fetchUsage])

  const handleToggleGlobalPause = async () => {
    if (!API_BASE_URL || !usage) return
    setBusy(true)
    const nextPaused = !usage.global_paused
    try {
      const res = await apiFetch("/usage/pause", {
        method: "POST",
        body: JSON.stringify({ paused: nextPaused }),
      })
      if (!res.ok) {
        toast({
          title: "Could not update global pause",
          variant: "error",
        })
        return
      }
      toast({
        title: nextPaused ? "All agents paused" : "All agents resumed",
        description: nextPaused
          ? "No new runs will start until resumed."
          : "Triggers and runs are active again.",
        variant: nextPaused ? "warning" : "success",
      })
      await fetchUsage()
    } catch {
      toast({
        title: "Network error",
        description: "Unable to reach the backend API.",
        variant: "error",
      })
    } finally {
      setBusy(false)
    }
  }

  const handleSaveLimits = async () => {
    if (!API_BASE_URL) return
    const cap = Number(capInput)
    const maxSteps = Number(maxStepsInput)
    if (!Number.isFinite(cap) || cap <= 0 || !Number.isFinite(maxSteps) || maxSteps <= 0) {
      toast({
        title: "Enter valid positive numbers",
        variant: "error",
      })
      return
    }
    setBusy(true)
    try {
      const res = await apiFetch("/usage/limits", {
        method: "PUT",
        body: JSON.stringify({
          spend_cap_usd: cap,
          max_steps_per_run: maxSteps,
        }),
      })
      if (!res.ok) {
        toast({
          title: "Could not save limits",
          variant: "error",
        })
        return
      }
      toast({
        title: "Limits updated",
        variant: "success",
      })
      setLimitsOpen(false)
      await fetchUsage()
    } catch {
      toast({
        title: "Network error",
        description: "Unable to reach the backend API.",
        variant: "error",
      })
    } finally {
      setBusy(false)
    }
  }

  const spendPct =
    usage && usage.spend_cap_usd > 0
      ? Math.min(100, Math.round((usage.month_spend_usd / usage.spend_cap_usd) * 100))
      : 0

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Usage</h1>
          <p className="text-sm text-muted-foreground">
            Track spend, tokens, safety caps, and the global pause switch.
          </p>
        </div>

        {usage && isOwner ? (
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              onClick={() => {
                setCapInput(String(usage.spend_cap_usd))
                setMaxStepsInput(String(usage.max_steps_per_run))
                setLimitsOpen(true)
              }}
            >
              <SlidersHorizontal className="size-4" />
              Edit limits
            </Button>
            <Button
              variant={usage.global_paused ? "default" : "destructive"}
              disabled={busy}
              onClick={() => void handleToggleGlobalPause()}
            >
              {usage.global_paused ? (
                <>
                  <Play className="size-4" />
                  Resume all runs
                </>
              ) : (
                <>
                  <Pause className="size-4" />
                  Global pause
                </>
              )}
            </Button>
          </div>
        ) : null}
      </div>

      {/* Loading skeleton */}
      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2">
          <Skeleton className="h-36 w-full" />
          <Skeleton className="h-36 w-full" />
          <Skeleton className="h-56 w-full" />
          <Skeleton className="h-56 w-full" />
        </div>
      ) : null}

      {/* Error state */}
      {!loading && error ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<AlertTriangle className="size-5" />}
              title="Could not load usage"
              description={error}
              action={
                <Button
                  variant="outline"
                  onClick={() => {
                    setLoading(true)
                    setError(null)
                    void fetchUsage()
                  }}
                >
                  Retry
                </Button>
              }
            />
          </CardContent>
        </Card>
      ) : null}

      {/* Empty state */}
      {!loading && !error && !usage ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<BarChart3 className="size-5" />}
              title="No usage data yet"
              description="Run an agent to see spend and token usage by agent and model."
              action={
                <Link href="/agents">
                  <Button variant="outline">Go to Agents</Button>
                </Link>
              }
            />
          </CardContent>
        </Card>
      ) : null}

      {!loading && !error && usage ? (
        <>
          {/* Caps with progress bars */}
          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Monthly spend cap</CardTitle>
                <CardDescription>
                  ${usage.month_spend_usd.toFixed(2)} of $
                  {usage.spend_cap_usd.toFixed(2)} used ({spendPct}%)
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="h-3 w-full overflow-hidden rounded-full bg-surface-subtle">
                  <div
                    className={`h-full rounded-full transition-all ${
                      spendPct >= 90
                        ? "bg-status-danger"
                        : spendPct >= 75
                          ? "bg-status-warning"
                          : "bg-primary"
                    }`}
                    style={{ width: `${spendPct}%` }}
                  />
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Tokens & step guardrails</CardTitle>
                <CardDescription>
                  {usage.month_tokens.toLocaleString()} tokens used this month
                </CardDescription>
              </CardHeader>
              <CardContent className="text-sm text-muted-foreground">
                Maximum steps per run:{" "}
                <span className="font-medium text-foreground">
                  {usage.max_steps_per_run}
                </span>
              </CardContent>
            </Card>
          </div>

          {/* Charts by agent and model */}
          <div className="grid gap-6 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Cost &amp; success rate by agent</CardTitle>
                <CardDescription>
                  Total spend in USD and run success rate per agent.
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                <UsageBarList items={usage.by_agent} metric="spend" />
                {usage.by_agent.some((a) => (a.total_runs ?? 0) > 0) ? (
                  <div className="flex flex-col gap-2 border-t border-border pt-3">
                    {usage.by_agent
                      .filter((a) => (a.total_runs ?? 0) > 0)
                      .map((a) => (
                        <div
                          key={`rate-${a.name}`}
                          className="flex items-center justify-between text-xs"
                        >
                          <span className="truncate font-medium">{a.name}</span>
                          <span className="tabular-nums text-muted-foreground">
                            {a.succeeded_runs ?? 0}/{a.total_runs ?? 0} runs
                            {a.success_rate !== null && a.success_rate !== undefined
                              ? ` · ${a.success_rate}% success`
                              : ""}
                          </span>
                        </div>
                      ))}
                  </div>
                ) : null}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Tokens by model</CardTitle>
                <CardDescription>Total tokens processed per model.</CardDescription>
              </CardHeader>
              <CardContent>
                <UsageBarList items={usage.by_model} metric="tokens" />
              </CardContent>
            </Card>
          </div>
        </>
      ) : null}

      {/* Edit limits modal */}
      <Modal open={limitsOpen} onOpenChange={setLimitsOpen}>
        <ModalContent>
          <ModalHeader>
            <ModalTitle>Edit workspace limits</ModalTitle>
            <ModalDescription>
              Set a monthly spend cap and maximum steps per run.
            </ModalDescription>
          </ModalHeader>
          <div className="mt-4 flex flex-col gap-4">
            <div className="flex flex-col gap-1.5">
              <label htmlFor="spend-cap" className="text-sm font-medium">
                Monthly spend cap (USD)
              </label>
              <Input
                id="spend-cap"
                type="number"
                min="1"
                step="1"
                value={capInput}
                onChange={(e) => setCapInput(e.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label htmlFor="max-steps" className="text-sm font-medium">
                Max steps per run
              </label>
              <Input
                id="max-steps"
                type="number"
                min="1"
                step="1"
                value={maxStepsInput}
                onChange={(e) => setMaxStepsInput(e.target.value)}
              />
            </div>
          </div>
          <ModalFooter>
            <ModalClose render={<Button variant="outline" />}>
              Cancel
            </ModalClose>
            <Button disabled={busy} onClick={() => void handleSaveLimits()}>
              Save limits
            </Button>
          </ModalFooter>
        </ModalContent>
      </Modal>
    </div>
  )
}
