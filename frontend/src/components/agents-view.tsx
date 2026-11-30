"use client"

import * as React from "react"
import Link from "next/link"
import {
  AlertTriangle,
  Bot,
  Copy,
  LayoutGrid,
  List,
  Pause,
  Play,
  Plus,
  Trash2,
} from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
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
import { Select } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { useToast } from "@/components/ui/toast"
import { useWorkspace } from "@/components/app-shell"
import { apiFetch } from "@/lib/api-client"

export type AgentStatus = "draft" | "live" | "paused"

export interface AgentItem {
  id: string
  name: string
  description?: string | null
  status: AgentStatus
  last_run_at?: string | null
  success_rate?: number | null
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? ""

const statusBadgeVariant: Record<AgentStatus, "outline" | "accent" | "default"> = {
  draft: "outline",
  live: "accent",
  paused: "default",
}

const statusLabel: Record<AgentStatus, string> = {
  draft: "Draft",
  live: "Live",
  paused: "Paused",
}

function formatLastRun(iso?: string | null): string {
  if (!iso) return "Never run"
  return new Date(iso).toLocaleString()
}

function formatSuccessRate(rate?: number | null): string {
  if (typeof rate !== "number") return "—"
  return `${Math.round(rate * 100)}%`
}

export function AgentsView() {
  const { toast } = useToast()
  const { role } = useWorkspace()
  const canEdit = role === "owner" || role === "builder"

  const [loading, setLoading] = React.useState(Boolean(API_BASE_URL))
  const [error, setError] = React.useState<string | null>(
    API_BASE_URL ? null : "Backend API URL is not configured."
  )
  const [agents, setAgents] = React.useState<AgentItem[]>([])
  const [viewMode, setViewMode] = React.useState<"cards" | "table">("cards")
  const [searchQuery, setSearchQuery] = React.useState("")
  const [statusFilter, setStatusFilter] = React.useState<"all" | AgentStatus>("all")
  const [busyId, setBusyId] = React.useState<string | null>(null)
  const [deleteTarget, setDeleteTarget] = React.useState<AgentItem | null>(null)

  const fetchAgents = React.useCallback(async () => {
    if (!API_BASE_URL) {
      setError("Backend API URL is not configured.")
      setLoading(false)
      return
    }
    try {
      const res = await apiFetch("/agents")
      if (!res.ok) {
        setError("Could not load agents from the API.")
        return
      }
      const data = (await res.json()) as AgentItem[]
      setAgents(Array.isArray(data) ? data : [])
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
      await fetchAgents()
      if (!active) return
    }
    void init()
    return () => {
      active = false
    }
  }, [fetchAgents])

  const handleRetry = () => {
    setLoading(true)
    setError(null)
    void fetchAgents()
  }

  const handleTogglePause = async (agent: AgentItem) => {
    if (!API_BASE_URL) return
    const action = agent.status === "paused" ? "resume" : "pause"
    setBusyId(agent.id)
    try {
      const res = await apiFetch(`/agents/${agent.id}/${action}`, {
        method: "POST",
      })
      if (!res.ok) {
        toast({
          title: `Could not ${action} agent`,
          description: "Please try again.",
          variant: "error",
        })
        return
      }
      toast({
        title: action === "pause" ? "Agent paused" : "Agent resumed",
        description: `${agent.name} is now ${action === "pause" ? "paused" : "live"}.`,
        variant: "success",
      })
      await fetchAgents()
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

  const handleDuplicate = async (agent: AgentItem) => {
    if (!API_BASE_URL) return
    setBusyId(agent.id)
    try {
      const res = await apiFetch(`/agents/${agent.id}/duplicate`, {
        method: "POST",
      })
      if (!res.ok) {
        toast({
          title: "Could not duplicate agent",
          description: "Please try again.",
          variant: "error",
        })
        return
      }
      toast({
        title: "Agent duplicated",
        description: `Created a draft copy of ${agent.name}.`,
        variant: "success",
      })
      await fetchAgents()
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

  const handleConfirmDelete = async () => {
    if (!API_BASE_URL || !deleteTarget) return
    const target = deleteTarget
    setBusyId(target.id)
    try {
      const res = await apiFetch(`/agents/${target.id}`, {
        method: "DELETE",
      })
      if (!res.ok) {
        toast({
          title: "Could not delete agent",
          description: "Please try again.",
          variant: "error",
        })
        return
      }
      toast({
        title: "Agent deleted",
        description: `${target.name} has been removed.`,
        variant: "success",
      })
      setDeleteTarget(null)
      await fetchAgents()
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

  const filteredAgents = agents.filter((agent) => {
    const matchesSearch = agent.name
      .toLowerCase()
      .includes(searchQuery.trim().toLowerCase())
    const matchesStatus =
      statusFilter === "all" || agent.status === statusFilter
    return matchesSearch && matchesStatus
  })

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Agents</h1>
          <p className="text-sm text-muted-foreground">
            Manage draft, live, and paused agents in this workspace.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link href="/templates">
            <Button variant="outline">Browse templates</Button>
          </Link>
          {canEdit ? (
            <Link href="/agents/new">
              <Button>
                <Plus className="size-4" />
                New agent
              </Button>
            </Link>
          ) : null}
        </div>
      </div>

      {/* Search, filter, and view toggle */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-1 flex-wrap items-center gap-3">
          <div className="w-full sm:max-w-xs">
            <Input
              placeholder="Search agents..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              aria-label="Search agents"
            />
          </div>
          <div className="w-40">
            <Select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) =>
                setStatusFilter(e.target.value as "all" | AgentStatus)
              }
              options={[
                { value: "all", label: "All statuses" },
                { value: "draft", label: "Draft" },
                { value: "live", label: "Live" },
                { value: "paused", label: "Paused" },
              ]}
            />
          </div>
        </div>

        <div
          role="group"
          aria-label="View mode"
          className="inline-flex items-center rounded-lg border border-border bg-surface-subtle p-1"
        >
          <Button
            size="sm"
            variant={viewMode === "cards" ? "secondary" : "ghost"}
            onClick={() => setViewMode("cards")}
            aria-pressed={viewMode === "cards"}
            aria-label="Card view"
          >
            <LayoutGrid className="size-4" />
            Cards
          </Button>
          <Button
            size="sm"
            variant={viewMode === "table" ? "secondary" : "ghost"}
            onClick={() => setViewMode("table")}
            aria-pressed={viewMode === "table"}
            aria-label="Table view"
          >
            <List className="size-4" />
            Table
          </Button>
        </div>
      </div>

      {/* Loading skeleton */}
      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Skeleton className="h-44 w-full" />
          <Skeleton className="h-44 w-full" />
          <Skeleton className="h-44 w-full" />
        </div>
      ) : null}

      {/* Error state */}
      {!loading && error ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<AlertTriangle className="size-5" />}
              title="Could not load agents"
              description={error}
              action={
                <Button variant="outline" onClick={handleRetry}>
                  Retry
                </Button>
              }
            />
          </CardContent>
        </Card>
      ) : null}

      {/* Empty state */}
      {!loading && !error && filteredAgents.length === 0 ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<Bot className="size-5" />}
              title={
                agents.length === 0
                  ? "No agents yet"
                  : "No matching agents"
              }
              description={
                agents.length === 0
                  ? "Start from a ready template or describe a new workflow in plain language."
                  : "Try clearing your search or changing the status filter."
              }
              action={
                agents.length === 0 ? (
                  <Link href="/templates">
                    <Button>Browse templates</Button>
                  </Link>
                ) : (
                  <Button
                    variant="outline"
                    onClick={() => {
                      setSearchQuery("")
                      setStatusFilter("all")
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

      {/* Card view */}
      {!loading && !error && filteredAgents.length > 0 && viewMode === "cards" ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {filteredAgents.map((agent) => (
            <Card key={agent.id} className="flex flex-col justify-between">
              <CardHeader>
                <div className="flex items-start justify-between gap-2">
                  <Link
                    href={`/agents/${agent.id}`}
                    className="min-w-0 hover:underline"
                  >
                    <CardTitle className="truncate">{agent.name}</CardTitle>
                  </Link>
                  <Badge variant={statusBadgeVariant[agent.status]}>
                    {statusLabel[agent.status]}
                  </Badge>
                </div>
                <CardDescription className="line-clamp-2">
                  {agent.description || "No description provided."}
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-1 text-xs text-muted-foreground">
                <div className="flex justify-between">
                  <span>Last run</span>
                  <span className="text-foreground">
                    {formatLastRun(agent.last_run_at)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span>Success rate</span>
                  <span className="tabular-nums text-foreground">
                    {formatSuccessRate(agent.success_rate)}
                  </span>
                </div>
              </CardContent>
              {canEdit ? (
                <CardFooter className="flex flex-wrap justify-between gap-2">
                <div className="flex items-center gap-1">
                  {agent.status !== "draft" ? (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busyId === agent.id}
                      onClick={() => void handleTogglePause(agent)}
                    >
                      {agent.status === "paused" ? (
                        <>
                          <Play className="size-3.5" />
                          Resume
                        </>
                      ) : (
                        <>
                          <Pause className="size-3.5" />
                          Pause
                        </>
                      )}
                    </Button>
                  ) : null}
                  <Button
                    size="icon-sm"
                    variant="ghost"
                    disabled={busyId === agent.id}
                    onClick={() => void handleDuplicate(agent)}
                    aria-label={`Duplicate ${agent.name}`}
                  >
                    <Copy className="size-3.5" />
                  </Button>
                </div>
                <Button
                  size="icon-sm"
                  variant="ghost"
                  disabled={busyId === agent.id}
                  onClick={() => setDeleteTarget(agent)}
                  aria-label={`Delete ${agent.name}`}
                >
                  <Trash2 className="size-3.5 text-destructive" />
                </Button>
              </CardFooter>
              ) : null}
            </Card>
          ))}
        </div>
      ) : null}

      {/* Table view */}
      {!loading && !error && filteredAgents.length > 0 && viewMode === "table" ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Name</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Last run</TableHead>
              <TableHead>Success rate</TableHead>
              <TableHead className="text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {filteredAgents.map((agent) => (
              <TableRow key={agent.id}>
                <TableCell className="font-medium">
                  <Link href={`/agents/${agent.id}`} className="hover:underline">
                    {agent.name}
                  </Link>
                </TableCell>
                <TableCell>
                  <Badge variant={statusBadgeVariant[agent.status]}>
                    {statusLabel[agent.status]}
                  </Badge>
                </TableCell>
                <TableCell className="text-muted-foreground">
                  {formatLastRun(agent.last_run_at)}
                </TableCell>
                <TableCell className="tabular-nums">
                  {formatSuccessRate(agent.success_rate)}
                </TableCell>
                <TableCell className="text-right">
                  <div className="inline-flex items-center gap-1">
                    {agent.status !== "draft" ? (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={busyId === agent.id}
                        onClick={() => void handleTogglePause(agent)}
                      >
                        {agent.status === "paused" ? "Resume" : "Pause"}
                      </Button>
                    ) : null}
                    <Button
                      size="icon-sm"
                      variant="ghost"
                      disabled={busyId === agent.id}
                      onClick={() => void handleDuplicate(agent)}
                      aria-label={`Duplicate ${agent.name}`}
                    >
                      <Copy className="size-3.5" />
                    </Button>
                    <Button
                      size="icon-sm"
                      variant="ghost"
                      disabled={busyId === agent.id}
                      onClick={() => setDeleteTarget(agent)}
                      aria-label={`Delete ${agent.name}`}
                    >
                      <Trash2 className="size-3.5 text-destructive" />
                    </Button>
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : null}

      {/* Delete confirmation modal */}
      <Modal
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null)
        }}
      >
        <ModalContent>
          <ModalHeader>
            <ModalTitle>Delete agent</ModalTitle>
            <ModalDescription>
              Are you sure you want to delete{" "}
              <span className="font-medium text-foreground">
                {deleteTarget?.name}
              </span>
              ? This action cannot be undone.
            </ModalDescription>
          </ModalHeader>
          <ModalFooter>
            <ModalClose render={<Button variant="outline" />}>
              Cancel
            </ModalClose>
            <Button
              variant="destructive"
              disabled={busyId === deleteTarget?.id}
              onClick={() => void handleConfirmDelete()}
            >
              Delete
            </Button>
          </ModalFooter>
        </ModalContent>
      </Modal>
    </div>
  )
}
