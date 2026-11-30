"use client"

import * as React from "react"
import Link from "next/link"
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Bot,
  Check,
  CheckSquare,
  RotateCcw,
  X,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { EmptyState } from "@/components/ui/empty-state"
import { Skeleton } from "@/components/ui/skeleton"
import { StatusPill, type RunStatus } from "@/components/ui/status-pill"
import { useToast } from "@/components/ui/toast"
import { OnboardingChecklist } from "@/components/onboarding-checklist"
import { useWorkspace } from "@/components/app-shell"
import { apiFetch } from "@/lib/api-client"

interface ApprovalItem {
  id: string
  run_id: string
  agent_name?: string
  what?: string
  created_at?: string
}

interface RunItem {
  id: string
  agent_name?: string
  status: RunStatus
  error_message?: string | null
  cost_usd?: number | null
  created_at?: string
}

interface UsageSummary {
  month_spend_usd?: number
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? ""

function isToday(iso?: string): boolean {
  if (!iso) return false
  const d = new Date(iso)
  const now = new Date()
  return (
    d.getFullYear() === now.getFullYear() &&
    d.getMonth() === now.getMonth() &&
    d.getDate() === now.getDate()
  )
}

export function HomeActionCenter() {
  const { toast } = useToast()
  const { role } = useWorkspace()
  const canApprove = role === "owner" || role === "approver"
  const canBuild = role === "owner" || role === "builder"

  const [loading, setLoading] = React.useState(Boolean(API_BASE_URL))
  const [error, setError] = React.useState<string | null>(
    API_BASE_URL ? null : "Backend API URL is not configured."
  )
  const [approvals, setApprovals] = React.useState<ApprovalItem[]>([])
  const [runs, setRuns] = React.useState<RunItem[]>([])
  const [agentsCount, setAgentsCount] = React.useState<number | null>(null)
  const [monthSpend, setMonthSpend] = React.useState<number | null>(null)
  const [busyId, setBusyId] = React.useState<string | null>(null)

  const fetchAll = React.useCallback(async () => {
    if (!API_BASE_URL) {
      setError("Backend API URL is not configured.")
      setLoading(false)
      return
    }
    try {
      const [approvalsRes, runsRes, agentsRes, usageRes] = await Promise.all([
        apiFetch("/approvals?filter=pending"),
        apiFetch("/runs"),
        apiFetch("/agents"),
        apiFetch("/usage"),
      ])

      if (!approvalsRes.ok && !runsRes.ok && !agentsRes.ok) {
        setError("Could not load workspace activity from the API.")
        return
      }

      if (approvalsRes.ok) {
        const data = (await approvalsRes.json()) as ApprovalItem[]
        setApprovals(Array.isArray(data) ? data : [])
      }
      if (runsRes.ok) {
        const data = (await runsRes.json()) as RunItem[]
        setRuns(Array.isArray(data) ? data : [])
      }
      if (agentsRes.ok) {
        const data = (await agentsRes.json()) as unknown[]
        setAgentsCount(Array.isArray(data) ? data.length : 0)
      }
      if (usageRes.ok) {
        const data = (await usageRes.json()) as UsageSummary
        setMonthSpend(
          typeof data.month_spend_usd === "number" ? data.month_spend_usd : 0
        )
      } else {
        setMonthSpend(0)
      }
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
      await fetchAll()
      if (!active) return
    }
    void init()
    return () => {
      active = false
    }
  }, [fetchAll])

  const handleRetryLoad = () => {
    setLoading(true)
    setError(null)
    void fetchAll()
  }

  const handleApprovalAction = async (
    approvalId: string,
    action: "approve" | "reject"
  ) => {
    if (!API_BASE_URL) return
    setBusyId(approvalId)
    try {
      const res = await apiFetch(`/approvals/${approvalId}/${action}`, {
        method: "POST",
        body: JSON.stringify(
          action === "reject" ? { reason: "Rejected from Home" } : {}
        ),
      })
      if (!res.ok) {
        toast({
          title: `Could not ${action} step`,
          description: "Please try again or open the Approval Inbox.",
          variant: "error",
        })
        return
      }
      toast({
        title: action === "approve" ? "Step approved" : "Step rejected",
        description:
          action === "approve"
            ? "The agent will continue running."
            : "The run has been stopped at this step.",
        variant: "success",
      })
      await fetchAll()
    } catch {
      toast({
        title: "Network error",
        description: "Unable to reach the backend API.",
        variant: "error",
      })
    } finally {
      setBusyId(null)
    }
  }

  const handleRetryRun = async (runId: string) => {
    if (!API_BASE_URL) return
    setBusyId(runId)
    try {
      const res = await apiFetch(`/runs/${runId}/retry`, {
        method: "POST",
      })
      if (!res.ok) {
        toast({
          title: "Could not retry run",
          description: "Open the Runs page to inspect the failure.",
          variant: "error",
        })
        return
      }
      toast({
        title: "Retry queued",
        description: "The run has been re-queued for execution.",
        variant: "success",
      })
      await fetchAll()
    } catch {
      toast({
        title: "Network error",
        description: "Unable to reach the backend API.",
        variant: "error",
      })
    } finally {
      setBusyId(null)
    }
  }

  const runsTodayCount = runs.filter((r) => isToday(r.created_at)).length
  const failedRuns = runs.filter((r) => r.status === "failed")
  const activeRuns = runs.filter(
    (r) => r.status === "running" || r.status === "waiting_approval"
  )
  const recentRuns = runs.slice(0, 5)
  const isBrandNewUser =
    !loading && !error && agentsCount === 0 && runs.length === 0 && approvals.length === 0

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Home</h1>
          <p className="text-sm text-muted-foreground">
            Review waiting approvals, active runs, and recent workspace activity.
          </p>
        </div>
        {canBuild ? (
          <Link href="/agents/new">
            <Button>
              <Bot className="size-4" />
              New agent
            </Button>
          </Link>
        ) : null}
      </div>

      {/* First-run onboarding checklist */}
      <OnboardingChecklist />

      {/* Top row of 4 real numbers */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Waiting for my approval</CardDescription>
          </CardHeader>
          <CardContent>
            {loading ? (
              <Skeleton className="h-8 w-16" />
            ) : error ? (
              <span className="text-sm text-muted-foreground">—</span>
            ) : (
              <p className="text-2xl font-semibold tabular-nums">
                {approvals.length}
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Runs today</CardDescription>
          </CardHeader>
          <CardContent>
            {loading ? (
              <Skeleton className="h-8 w-16" />
            ) : error ? (
              <span className="text-sm text-muted-foreground">—</span>
            ) : (
              <p className="text-2xl font-semibold tabular-nums">
                {runsTodayCount}
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Failed runs</CardDescription>
          </CardHeader>
          <CardContent>
            {loading ? (
              <Skeleton className="h-8 w-16" />
            ) : error ? (
              <span className="text-sm text-muted-foreground">—</span>
            ) : (
              <p className="text-2xl font-semibold tabular-nums">
                {failedRuns.length}
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Spend this month</CardDescription>
          </CardHeader>
          <CardContent>
            {loading ? (
              <Skeleton className="h-8 w-20" />
            ) : error ? (
              <span className="text-sm text-muted-foreground">—</span>
            ) : (
              <p className="text-2xl font-semibold tabular-nums">
                ${(monthSpend ?? 0).toFixed(2)}
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Error state with Retry */}
      {error ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<AlertTriangle className="size-5" />}
              title="Could not load workspace activity"
              description={error}
              action={
                <Button variant="outline" onClick={handleRetryLoad}>
                  Retry
                </Button>
              }
            />
          </CardContent>
        </Card>
      ) : null}

      {/* New user onboarding empty state */}
      {isBrandNewUser ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<Bot className="size-5" />}
              title="Create your first agent"
              description="Describe a workflow in plain language, test it with sample data, and approve risky steps before they run."
              action={
                <div className="flex flex-wrap items-center justify-center gap-2">
                  <Link href="/agents">
                    <Button>Create an agent</Button>
                  </Link>
                  <Link href="/templates">
                    <Button variant="outline">Browse templates</Button>
                  </Link>
                </div>
              }
            />
          </CardContent>
        </Card>
      ) : null}

      {/* Main action grid */}
      {!error && !isBrandNewUser ? (
        <div className="grid gap-6 lg:grid-cols-2">
          {/* Needs your attention */}
          <Card>
            <CardHeader className="flex flex-row items-center justify-between gap-2">
              <div>
                <CardTitle>Needs your attention</CardTitle>
                <CardDescription>
                  Pending approvals and failed runs ready for action.
                </CardDescription>
              </div>
              <Link
                href="/approvals"
                className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
              >
                Approval Inbox
                <ArrowRight className="size-3.5" />
              </Link>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              {loading ? (
                <>
                  <Skeleton className="h-16 w-full" />
                  <Skeleton className="h-16 w-full" />
                </>
              ) : approvals.length === 0 && failedRuns.length === 0 ? (
                <EmptyState
                  icon={<CheckSquare className="size-5" />}
                  title="Nothing needs your attention"
                  description="Pending approvals and failed runs will appear here."
                />
              ) : (
                <>
                  {approvals.map((item) => (
                    <div
                      key={item.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface-subtle/50 p-3"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <StatusPill status="waiting_approval" />
                          <span className="truncate text-sm font-medium">
                            {item.agent_name || "Agent run"}
                          </span>
                        </div>
                        <p className="mt-1 truncate text-xs text-muted-foreground">
                          {item.what || "Approval required"}
                        </p>
                      </div>
                      {canApprove ? (
                        <div className="flex items-center gap-2">
                          <Button
                            size="sm"
                            disabled={busyId === item.id}
                            onClick={() =>
                              void handleApprovalAction(item.id, "approve")
                            }
                          >
                            <Check className="size-3.5" />
                            Approve
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={busyId === item.id}
                            onClick={() =>
                              void handleApprovalAction(item.id, "reject")
                            }
                          >
                            <X className="size-3.5" />
                            Reject
                          </Button>
                        </div>
                      ) : null}
                    </div>
                  ))}

                  {failedRuns.map((run) => (
                    <div
                      key={run.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface-subtle/50 p-3"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <StatusPill status="failed" />
                          <span className="truncate text-sm font-medium">
                            {run.agent_name || "Agent run"}
                          </span>
                        </div>
                        <p className="mt-1 truncate text-xs text-muted-foreground">
                          {run.error_message || "Run failed"}
                        </p>
                      </div>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={busyId === run.id}
                        onClick={() => void handleRetryRun(run.id)}
                      >
                        <RotateCcw className="size-3.5" />
                        Retry
                      </Button>
                    </div>
                  ))}
                </>
              )}
            </CardContent>
          </Card>

          {/* Active runs & Recent activity */}
          <div className="flex flex-col gap-6">
            <Card>
              <CardHeader className="flex flex-row items-center justify-between gap-2">
                <div>
                  <CardTitle>Active runs</CardTitle>
                  <CardDescription>
                    Workflows currently running or paused for approval.
                  </CardDescription>
                </div>
                <Link
                  href="/runs"
                  className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                >
                  All runs
                  <ArrowRight className="size-3.5" />
                </Link>
              </CardHeader>
              <CardContent className="flex flex-col gap-2">
                {loading ? (
                  <Skeleton className="h-14 w-full" />
                ) : activeRuns.length === 0 ? (
                  <EmptyState
                    icon={<Activity className="size-5" />}
                    title="No active runs"
                    description="Start a test run or wait for a trigger to fire."
                    action={
                      <Link href="/agents">
                        <Button variant="outline" size="sm">
                          Open Agents
                        </Button>
                      </Link>
                    }
                  />
                ) : (
                  activeRuns.map((run) => (
                    <Link
                      key={run.id}
                      href="/runs"
                      className="flex items-center justify-between gap-3 rounded-lg border border-border p-3 transition-colors hover:bg-muted/50"
                    >
                      <span className="truncate text-sm font-medium">
                        {run.agent_name || "Agent run"}
                      </span>
                      <StatusPill status={run.status} />
                    </Link>
                  ))
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Recent activity</CardTitle>
                <CardDescription>Latest runs in this workspace.</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-2">
                {loading ? (
                  <>
                    <Skeleton className="h-12 w-full" />
                    <Skeleton className="h-12 w-full" />
                  </>
                ) : recentRuns.length === 0 ? (
                  <p className="text-sm text-muted-foreground">
                    No runs recorded yet.
                  </p>
                ) : (
                  recentRuns.map((run) => (
                    <div
                      key={run.id}
                      className="flex items-center justify-between gap-3 rounded-lg border border-border p-3"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium">
                          {run.agent_name || "Agent run"}
                        </p>
                        {run.created_at ? (
                          <p className="text-xs text-muted-foreground">
                            {new Date(run.created_at).toLocaleString()}
                          </p>
                        ) : null}
                      </div>
                      <StatusPill status={run.status} />
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      ) : null}
    </div>
  )
}
