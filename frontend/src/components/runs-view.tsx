"use client"

import * as React from "react"
import Link from "next/link"
import { Activity, AlertTriangle, ArrowRight } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { EmptyState } from "@/components/ui/empty-state"
import { Input } from "@/components/ui/input"
import { Select } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { StatusPill, type RunStatus } from "@/components/ui/status-pill"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { apiFetch } from "@/lib/api-client"

export interface RunSummaryItem {
  id: string
  agent_id?: string
  agent_name: string
  status: RunStatus
  dry_run?: boolean
  cost_usd?: number | null
  created_at: string
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? ""

type DateFilter = "all" | "today" | "7d" | "30d"

function matchesDateFilter(iso: string, filter: DateFilter, nowMs: number): boolean {
  if (filter === "all" || !nowMs) return true
  const ts = new Date(iso).getTime()
  const diffDays = (nowMs - ts) / (1000 * 60 * 60 * 24)
  if (filter === "today") return diffDays <= 1
  if (filter === "7d") return diffDays <= 7
  if (filter === "30d") return diffDays <= 30
  return true
}

export function RunsView() {
  const [loading, setLoading] = React.useState(Boolean(API_BASE_URL))
  const [error, setError] = React.useState<string | null>(
    API_BASE_URL ? null : "Backend API URL is not configured."
  )
  const [runs, setRuns] = React.useState<RunSummaryItem[]>([])
  const [search, setSearch] = React.useState("")
  const [agentFilter, setAgentFilter] = React.useState("all")
  const [statusFilter, setStatusFilter] = React.useState<"all" | RunStatus>("all")
  const [dateFilter, setDateFilter] = React.useState<DateFilter>("all")
  const [page, setPage] = React.useState(1)
  const [nowMs, setNowMs] = React.useState(0)
  const pageSize = 10

  React.useEffect(() => {
    queueMicrotask(() => setNowMs(Date.now()))
  }, [])

  const fetchRuns = React.useCallback(async () => {
    if (!API_BASE_URL) {
      setError("Backend API URL is not configured.")
      setLoading(false)
      return
    }
    try {
      const params = new URLSearchParams()
      if (search.trim()) params.set("q", search.trim())
      if (statusFilter !== "all") params.set("status", statusFilter)
      if (dateFilter !== "all" && nowMs > 0) {
        const days = dateFilter === "today" ? 1 : dateFilter === "7d" ? 7 : 30
        params.set("date_from", new Date(nowMs - days * 86400_000).toISOString())
      }
      const query = params.toString()
      const res = await apiFetch(query ? `/runs?${query}` : "/runs")
      if (!res.ok) {
        setError("Could not load runs from the API.")
        return
      }
      const data = (await res.json()) as RunSummaryItem[]
      setRuns(Array.isArray(data) ? data : [])
      setError(null)
    } catch {
      setError("Unable to reach the backend API.")
    } finally {
      setLoading(false)
    }
  }, [search, statusFilter, dateFilter, nowMs])

  React.useEffect(() => {
    if (!API_BASE_URL) return
    let active = true
    async function init() {
      await fetchRuns()
      if (!active) return
    }
    void init()
    return () => {
      active = false
    }
  }, [fetchRuns])

  const hasLiveRuns = runs.some(
    (r) => r.status === "running" || r.status === "waiting_approval"
  )

  React.useEffect(() => {
    if (!API_BASE_URL || !hasLiveRuns) return
    const interval = window.setInterval(() => {
      void fetchRuns()
    }, 5000)
    return () => window.clearInterval(interval)
  }, [fetchRuns, hasLiveRuns])

  const agentOptions = Array.from(new Set(runs.map((r) => r.agent_name))).sort()

  const filtered = runs.filter((run) => {
    const matchesAgent =
      agentFilter === "all" || run.agent_name === agentFilter
    const matchesStatus =
      statusFilter === "all" || run.status === statusFilter
    const matchesDate = matchesDateFilter(run.created_at, dateFilter, nowMs)
    return matchesAgent && matchesStatus && matchesDate
  })

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize))
  const currentPage = Math.min(page, totalPages)
  const paginated = filtered.slice(
    (currentPage - 1) * pageSize,
    currentPage * pageSize
  )

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Runs</h1>
          <p className="text-sm text-muted-foreground">
            Inspect live and completed workflow executions.
          </p>
        </div>
        <Link href="/agents">
          <Button variant="outline">Open Agents</Button>
        </Link>
      </div>

      {/* Filters */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Input
          placeholder="Search agent, run ID, or step output..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          aria-label="Search runs"
        />
        <Select
          aria-label="Filter by agent"
          value={agentFilter}
          onChange={(e) => setAgentFilter(e.target.value)}
          options={[
            { value: "all", label: "All agents" },
            ...agentOptions.map((name) => ({ value: name, label: name })),
          ]}
        />
        <Select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) =>
            setStatusFilter(e.target.value as "all" | RunStatus)
          }
          options={[
            { value: "all", label: "All statuses" },
            { value: "running", label: "Running" },
            { value: "waiting_approval", label: "Waiting approval" },
            { value: "succeeded", label: "Succeeded" },
            { value: "failed", label: "Failed" },
          ]}
        />
        <Select
          aria-label="Filter by date"
          value={dateFilter}
          onChange={(e) => setDateFilter(e.target.value as DateFilter)}
          options={[
            { value: "all", label: "All dates" },
            { value: "today", label: "Last 24 hours" },
            { value: "7d", label: "Last 7 days" },
            { value: "30d", label: "Last 30 days" },
          ]}
        />
      </div>

      {/* Loading skeleton */}
      {loading ? (
        <div className="flex flex-col gap-2">
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </div>
      ) : null}

      {/* Error state */}
      {!loading && error ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<AlertTriangle className="size-5" />}
              title="Could not load runs"
              description={error}
              action={
                <Button
                  variant="outline"
                  onClick={() => {
                    setLoading(true)
                    setError(null)
                    void fetchRuns()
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
      {!loading && !error && filtered.length === 0 ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<Activity className="size-5" />}
              title={runs.length === 0 ? "No runs yet" : "No matching runs"}
              description={
                runs.length === 0
                  ? "Run an agent from the builder or trigger it to see execution logs here."
                  : "Try clearing your search or changing the filters."
              }
              action={
                runs.length === 0 ? (
                  <Link href="/agents">
                    <Button>Go to Agents</Button>
                  </Link>
                ) : (
                  <Button
                    variant="outline"
                    onClick={() => {
                      setSearch("")
                      setAgentFilter("all")
                      setStatusFilter("all")
                      setDateFilter("all")
                    }}
                  >
                    Clear filters
                  </Button>
                )
              }
            />
          </CardContent>
        </Card>
      ) : null}

      {/* Runs table */}
      {!loading && !error && filtered.length > 0 ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Agent</TableHead>
              <TableHead>Run ID</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Started</TableHead>
              <TableHead>Cost</TableHead>
              <TableHead className="text-right">Details</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {paginated.map((run) => (
              <TableRow key={run.id}>
                <TableCell className="font-medium">{run.agent_name}</TableCell>
                <TableCell className="font-mono text-xs text-muted-foreground">
                  {run.id}
                </TableCell>
                <TableCell>
                  <StatusPill status={run.status} />
                </TableCell>
                <TableCell className="text-muted-foreground">
                  {new Date(run.created_at).toLocaleString()}
                </TableCell>
                <TableCell className="tabular-nums">
                  {typeof run.cost_usd === "number"
                    ? `$${run.cost_usd.toFixed(4)}`
                    : "—"}
                </TableCell>
                <TableCell className="text-right">
                  <Link href={`/runs/${run.id}`}>
                    <Button size="sm" variant="ghost">
                      View
                      <ArrowRight className="size-3.5" />
                    </Button>
                  </Link>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : null}

      {!loading && !error && filtered.length > pageSize ? (
        <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
          <span>
            Page {currentPage} of {totalPages} ({filtered.length} runs)
          </span>
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={currentPage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Previous
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={currentPage >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            >
              Next
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  )
}
