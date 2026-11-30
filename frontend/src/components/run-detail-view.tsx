"use client"

import * as React from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  CheckSquare,
  Play,
  RotateCcw,
} from "lucide-react"
import { Badge } from "@/components/ui/badge"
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
import { apiFetch } from "@/lib/api-client"

export interface RunStepDetail {
  id: string
  step_index: number
  title: string
  step_type: string
  status: RunStatus
  inputs?: unknown
  outputs?: unknown
  tool_calls?: unknown
  model_used?: string | null
  tokens_total?: number | null
  cost_usd?: number | null
  latency_ms?: number | null
  error_message?: string | null
}

export interface RunDetail {
  id: string
  agent_name: string
  status: RunStatus
  dry_run?: boolean
  replayed_from?: string | null
  approval_id?: string | null
  cost_usd?: number | null
  created_at: string
  steps: RunStepDetail[]
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? ""

function formatJson(value: unknown): string | null {
  if (value === null || value === undefined) return null
  if (typeof value === "string") return value
  return JSON.stringify(value, null, 2)
}

export function RunDetailView({ runId }: { runId: string }) {
  const router = useRouter()
  const { toast } = useToast()

  const [loading, setLoading] = React.useState(Boolean(API_BASE_URL))
  const [error, setError] = React.useState<string | null>(
    API_BASE_URL ? null : "Backend API URL is not configured."
  )
  const [run, setRun] = React.useState<RunDetail | null>(null)
  const [retrying, setRetrying] = React.useState(false)
  const [replaying, setReplaying] = React.useState(false)

  const fetchRun = React.useCallback(async () => {
    if (!API_BASE_URL) {
      setError("Backend API URL is not configured.")
      setLoading(false)
      return
    }
    try {
      const res = await apiFetch(`/runs/${runId}`)
      if (res.status === 404) {
        setRun(null)
        setError(null)
        return
      }
      if (!res.ok) {
        setError("Could not load run details from the API.")
        return
      }
      const data = (await res.json()) as RunDetail
      setRun(data)
      setError(null)
    } catch {
      setError("Unable to reach the backend API.")
    } finally {
      setLoading(false)
    }
  }, [runId])

  React.useEffect(() => {
    if (!API_BASE_URL) return
    let active = true
    async function init() {
      await fetchRun()
      if (!active) return
    }
    void init()
  return () => {
      active = false
    }
  }, [fetchRun])

  const isLive = run?.status === "running" || run?.status === "waiting_approval"

  React.useEffect(() => {
    if (!API_BASE_URL || !isLive) return
    const interval = window.setInterval(() => {
      void fetchRun()
    }, 5000)
  return () => window.clearInterval(interval)
  }, [fetchRun, isLive])

  const handleRetryStep = async (stepId?: string) => {
    if (!API_BASE_URL || !run) return
    setRetrying(true)
    try {
      const path = stepId
        ? `/runs/${run.id}/steps/${stepId}/retry`
        : `/runs/${run.id}/retry`
      const res = await apiFetch(path, {
        method: "POST",
      })
      if (!res.ok) {
        toast({
          title: "Could not retry step",
          description: "Please try again.",
          variant: "error",
        })
        return
      }
      toast({
        title: "Retry queued",
        description: "The failed step has been queued to run again.",
        variant: "success",
      })
      await fetchRun()
    } catch {
      toast({
        title: "Network error",
        description: "Unable to reach the backend API.",
        variant: "error",
      })
    } finally {
      setRetrying(false)
    }
  }

  const handleDryRunReplay = async () => {
    if (!API_BASE_URL || !run) return
    setReplaying(true)
    try {
      const res = await apiFetch(`/runs/${run.id}/replay`, {
        method: "POST",
        body: JSON.stringify({ dry_run: true }),
      })
      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        toast({
          title: "Replay failed",
          description: err.detail || "Could not replay this run.",
          variant: "error",
        })
        return
      }
      const data = (await res.json()) as { id: string }
      toast({
        title: "Dry-run replay started",
        description: "Write and external tools will be simulated safely.",
        variant: "success",
      })
      router.push(`/runs/${data.id}`)
    } finally {
      setReplaying(false)
    }
  }

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Link href="/runs">
            <Button variant="outline" size="sm">
              <ArrowLeft className="size-4" />
              All runs
            </Button>
          </Link>
          <div>
            <h1 className="text-xl font-semibold tracking-tight">
              {run?.agent_name || "Run detail"}
            </h1>
            <p className="font-mono text-xs text-muted-foreground">{runId}</p>
          </div>
        </div>

        {run ? (
          <div className="flex flex-wrap items-center gap-2">
            {run.dry_run ? <Badge variant="outline">Dry run</Badge> : null}
            <StatusPill status={run.status} />
            {run.status === "succeeded" || run.status === "failed" ? (
              <Button
                size="sm"
                variant="outline"
                disabled={replaying}
                onClick={() => void handleDryRunReplay()}
              >
                <Play className="size-4" />
                Replay (dry run)
              </Button>
            ) : null}
            {run.status === "waiting_approval" ? (
              <Link href="/approvals">
                <Button size="sm">
                  <CheckSquare className="size-4" />
                  Review approval
                </Button>
              </Link>
            ) : null}
            {run.status === "failed" ? (
              <Button
                size="sm"
                variant="outline"
                disabled={retrying}
                onClick={() => void handleRetryStep()}
              >
                <RotateCcw className="size-4" />
                Retry failed step
              </Button>
            ) : null}
          </div>
        ) : null}
      </div>

      {/* Loading skeleton */}
      {loading ? (
        <div className="flex flex-col gap-3">
          <Skeleton className="h-28 w-full" />
          <Skeleton className="h-28 w-full" />
        </div>
      ) : null}

      {/* Error state */}
      {!loading && error ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<AlertTriangle className="size-5" />}
              title="Could not load run"
              description={error}
              action={
                <Button
                  variant="outline"
                  onClick={() => {
                    setLoading(true)
                    setError(null)
                    void fetchRun()
                  }}
                >
                  Retry
                </Button>
              }
            />
          </CardContent>
        </Card>
      ) : null}

      {/* Not found */}
      {!loading && !error && !run ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<Activity className="size-5" />}
              title="Run not found"
              description="This run may have been removed or belongs to another workspace."
              action={
                <Link href="/runs">
                  <Button variant="outline">Back to Runs</Button>
                </Link>
              }
            />
          </CardContent>
        </Card>
      ) : null}

      {/* Step timeline */}
      {!loading && !error && run ? (
        <div className="flex flex-col gap-4">
          {run.steps.map((step) => {
            const inputsText = formatJson(step.inputs)
            const outputsText = formatJson(step.outputs)
            const toolsText = formatJson(step.tool_calls)
  return (
              <Card key={step.id}>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <CardTitle>
                        {step.step_index + 1}. {step.title}
                      </CardTitle>
                      <Badge variant="outline">{step.step_type}</Badge>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusPill status={step.status} />
                      {step.status === "failed" ? (
                        <Button
                          size="xs"
                          variant="outline"
                          disabled={retrying}
                          onClick={() => void handleRetryStep(step.id)}
                        >
                          <RotateCcw className="size-3" />
                          Retry step
                        </Button>
                      ) : null}
                    </div>
                  </div>
                  <CardDescription className="flex flex-wrap gap-4 text-xs">
                    {step.model_used ? <span>Model: {step.model_used}</span> : null}
                    {typeof step.tokens_total === "number" ? (
                      <span>Tokens: {step.tokens_total}</span>
                    ) : null}
                    {typeof step.cost_usd === "number" ? (
                      <span>Cost: ${step.cost_usd.toFixed(4)}</span>
                    ) : null}
                    {typeof step.latency_ms === "number" ? (
                      <span>Latency: {step.latency_ms}ms</span>
                    ) : null}
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex flex-col gap-3">
                  {step.error_message ? (
                    <div className="rounded-md border border-status-danger-border bg-status-danger-bg p-3 text-xs text-status-danger">
                      {step.error_message}
                    </div>
                  ) : null}
                  {inputsText ? (
                    <div>
                      <p className="text-xs font-medium text-muted-foreground">
                        Inputs
                      </p>
                      <pre className="mt-1 overflow-x-auto rounded-md border border-border bg-surface-subtle p-2.5 font-mono text-xs">
                        {inputsText}
                      </pre>
                    </div>
                  ) : null}
                  {toolsText ? (
                    <div>
                      <p className="text-xs font-medium text-muted-foreground">
                        Tool calls
                      </p>
                      <pre className="mt-1 overflow-x-auto rounded-md border border-border bg-surface-subtle p-2.5 font-mono text-xs">
                        {toolsText}
                      </pre>
                    </div>
                  ) : null}
                  {outputsText ? (
                    <div>
                      <p className="text-xs font-medium text-muted-foreground">
                        Outputs
                      </p>
                      <pre className="mt-1 overflow-x-auto rounded-md border border-border bg-surface-subtle p-2.5 font-mono text-xs">
                        {outputsText}
                      </pre>
                    </div>
                  ) : null}
                </CardContent>
              </Card>
            )
          })}
        </div>
      ) : null}
    </div>
  )
}
