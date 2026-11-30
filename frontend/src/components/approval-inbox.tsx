"use client"

import * as React from "react"
import Link from "next/link"
import {
  AlertTriangle,
  Check,
  CheckSquare,
  Clock,
  Pencil,
  X,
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
import { StatusPill } from "@/components/ui/status-pill"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useToast } from "@/components/ui/toast"
import { useWorkspace } from "@/components/app-shell"
import { apiFetch } from "@/lib/api-client"

export type ApprovalFilter = "pending" | "decided" | "mine"

export interface ApprovalDecisionRecord {
  id: string
  decision: "approved" | "edited_and_approved" | "rejected"
  decided_by: string
  reason?: string | null
  decided_at: string
}

export interface ApprovalDetail {
  id: string
  run_id: string
  agent_name: string
  action_type: string
  status: "pending" | "approved" | "rejected"
  what: string
  why: string
  content: string
  run_context?: string | null
  expires_at?: string | null
  created_at: string
  decisions?: ApprovalDecisionRecord[]
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? ""

function formatCountdown(expiresAt?: string | null, nowMs?: number): string | null {
  if (!expiresAt || !nowMs) return null
  const diff = new Date(expiresAt).getTime() - nowMs
  if (diff <= 0) return "Deadline passed"
  const mins = Math.floor(diff / 60000)
  const hours = Math.floor(mins / 60)
  const remMins = mins % 60
  if (hours > 0) return `${hours}h ${remMins}m left`
  return `${remMins}m left`
}

export function ApprovalInbox() {
  const { toast } = useToast()
  const { role } = useWorkspace()
  const canApprove = role === "owner" || role === "approver"

  const [filter, setFilter] = React.useState<ApprovalFilter>("pending")
  const [loading, setLoading] = React.useState(Boolean(API_BASE_URL))
  const [error, setError] = React.useState<string | null>(
    API_BASE_URL ? null : "Backend API URL is not configured."
  )
  const [items, setItems] = React.useState<ApprovalDetail[]>([])
  const [selectedId, setSelectedId] = React.useState<string | null>(null)
  const [checkedIds, setCheckedIds] = React.useState<string[]>([])
  const [busy, setBusy] = React.useState(false)

  const [editingContent, setEditingContent] = React.useState(false)
  const [draftContent, setDraftContent] = React.useState("")
  const [rejectOpen, setRejectOpen] = React.useState(false)
  const [rejectReason, setRejectReason] = React.useState("")
  const [nowMs, setNowMs] = React.useState<number>(0)

  React.useEffect(() => {
    queueMicrotask(() => setNowMs(Date.now()))
    const timer = window.setInterval(() => setNowMs(Date.now()), 30000)
    return () => window.clearInterval(timer)
  }, [])

  const fetchApprovals = React.useCallback(async (activeFilter: ApprovalFilter) => {
    if (!API_BASE_URL) {
      setError("Backend API URL is not configured.")
      setLoading(false)
      return
    }
    try {
      const res = await apiFetch(`/approvals?filter=${activeFilter}`)
      if (!res.ok) {
        setError("Could not load approvals from the API.")
        return
      }
      const data = (await res.json()) as ApprovalDetail[]
      const list = Array.isArray(data) ? data : []
      setItems(list)
      setSelectedId((prev) =>
        prev && list.some((i) => i.id === prev) ? prev : (list[0]?.id ?? null)
      )
      setCheckedIds([])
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
      await fetchApprovals(filter)
      if (!active) return
    }
    void init()
    return () => {
      active = false
    }
  }, [fetchApprovals, filter])

  const selected = items.find((i) => i.id === selectedId) ?? null

  const handleFilterChange = (next: ApprovalFilter) => {
    setFilter(next)
    setEditingContent(false)
    if (API_BASE_URL) {
      setLoading(true)
      setError(null)
    }
  }

  const handleApprove = React.useCallback(
    async (id: string, edited?: string) => {
      if (!API_BASE_URL) return
      setBusy(true)
      try {
        const res = await apiFetch(`/approvals/${id}/approve`, {
          method: "POST",
          body: JSON.stringify(
            edited !== undefined ? { edited_content: edited } : {}
          ),
        })
        if (!res.ok) {
          toast({
            title: "Could not approve item",
            description: "Please try again.",
            variant: "error",
          })
          return
        }
        toast({
          title: edited !== undefined ? "Edited and approved" : "Approved",
          description: "The agent run will resume from this step.",
          variant: "success",
        })
        setEditingContent(false)
        await fetchApprovals(filter)
      } catch {
        toast({
          title: "Network error",
          description: "Unable to reach the backend API.",
          variant: "error",
        })
      } finally {
        setBusy(false)
      }
    },
    [fetchApprovals, filter, toast]
  )

  const handleReject = async () => {
    if (!API_BASE_URL || !selected || !rejectReason.trim()) return
    setBusy(true)
    try {
      const res = await apiFetch(`/approvals/${selected.id}/reject`, {
        method: "POST",
        body: JSON.stringify({ reason: rejectReason.trim() }),
      })
      if (!res.ok) {
        toast({
          title: "Could not reject item",
          description: "Please try again.",
          variant: "error",
        })
        return
      }
      toast({
        title: "Rejected",
        description: "The run has been stopped with your reason.",
        variant: "warning",
      })
      setRejectOpen(false)
      setRejectReason("")
      await fetchApprovals(filter)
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

  const handleBulkApprove = async () => {
    if (!API_BASE_URL || checkedIds.length === 0) return
    setBusy(true)
    try {
      const res = await apiFetch("/approvals/bulk-approve", {
        method: "POST",
        body: JSON.stringify({ approval_ids: checkedIds }),
      })
      if (!res.ok) {
        toast({
          title: "Bulk approve failed",
          description: "Please try approving items individually.",
          variant: "error",
        })
        return
      }
      toast({
        title: `Approved ${checkedIds.length} item(s)`,
        description: "Selected runs will resume.",
        variant: "success",
      })
      await fetchApprovals(filter)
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

  const selectSimilar = () => {
    if (!selected) return
    const matching = items
      .filter(
        (i) =>
          i.status === "pending" &&
          i.agent_name === selected.agent_name &&
          i.action_type === selected.action_type
      )
      .map((i) => i.id)
    setCheckedIds(matching)
  }

  // Keyboard shortcuts (j/k, a, e, r)
  React.useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return
      }
      if (items.length === 0) return

      const key = event.key.toLowerCase()
      const idx = items.findIndex((i) => i.id === selectedId)
      if (key === "j" || event.key === "ArrowDown") {
        event.preventDefault()
        const next = items[Math.min(items.length - 1, idx + 1)]
        if (next) {
          setSelectedId(next.id)
          setEditingContent(false)
        }
      } else if (key === "k" || event.key === "ArrowUp") {
        event.preventDefault()
        const prev = items[Math.max(0, idx - 1)]
        if (prev) {
          setSelectedId(prev.id)
          setEditingContent(false)
        }
      } else if (selected && selected.status === "pending") {
        if (key === "a") {
          event.preventDefault()
          void handleApprove(selected.id)
        } else if (key === "e") {
          event.preventDefault()
          setDraftContent(selected.content)
          setEditingContent(true)
        } else if (key === "r") {
          event.preventDefault()
          setRejectOpen(true)
        }
      }
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [handleApprove, items, selected, selectedId])

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Approval Inbox
          </h1>
          <p className="text-sm text-muted-foreground">
            Review what each agent wants to do before any external action runs.
          </p>
        </div>
        <div className="hidden items-center gap-2 text-xs text-muted-foreground md:flex">
          <span>Shortcuts:</span>
          <kbd className="rounded border border-border bg-surface-subtle px-1.5 py-0.5 font-mono">
            J/K
          </kbd>
          <span>navigate</span>
          <kbd className="rounded border border-border bg-surface-subtle px-1.5 py-0.5 font-mono">
            A
          </kbd>
          <span>approve</span>
          <kbd className="rounded border border-border bg-surface-subtle px-1.5 py-0.5 font-mono">
            E
          </kbd>
          <span>edit</span>
          <kbd className="rounded border border-border bg-surface-subtle px-1.5 py-0.5 font-mono">
            R
          </kbd>
          <span>reject</span>
        </div>
      </div>

      {/* Filter tabs + bulk actions */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs
          value={filter}
          onValueChange={(val) => handleFilterChange(val as ApprovalFilter)}
        >
          <TabsList>
            <TabsTrigger value="pending">Pending</TabsTrigger>
            <TabsTrigger value="decided">Decided</TabsTrigger>
            <TabsTrigger value="mine">Mine</TabsTrigger>
          </TabsList>
        </Tabs>

        {checkedIds.length > 0 ? (
          <div className="flex items-center gap-2">
            <span className="text-xs text-muted-foreground">
              {checkedIds.length} selected
            </span>
            <Button
              size="sm"
              disabled={busy}
              onClick={() => void handleBulkApprove()}
            >
              <Check className="size-3.5" />
              Approve selected
            </Button>
          </div>
        ) : null}
      </div>

      {/* Loading skeleton */}
      {loading ? (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="flex flex-col gap-2 lg:col-span-5">
            <Skeleton className="h-20 w-full" />
            <Skeleton className="h-20 w-full" />
          </div>
          <Skeleton className="h-80 w-full lg:col-span-7" />
        </div>
      ) : null}

      {/* Error state */}
      {!loading && error ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<AlertTriangle className="size-5" />}
              title="Could not load approvals"
              description={error}
              action={
                <Button
                  variant="outline"
                  onClick={() => {
                    setLoading(true)
                    setError(null)
                    void fetchApprovals(filter)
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
      {!loading && !error && items.length === 0 ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<CheckSquare className="size-5" />}
              title="No approvals in this view"
              description="When an agent reaches a step that requires human sign-off, it will appear here."
              action={
                <Link href="/runs">
                  <Button variant="outline">View Runs</Button>
                </Link>
              }
            />
          </CardContent>
        </Card>
      ) : null}

      {/* Split view */}
      {!loading && !error && items.length > 0 ? (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Left list */}
          <div className="flex flex-col gap-2 lg:col-span-5">
            {items.map((item) => {
              const isSelected = item.id === selectedId
              const isChecked = checkedIds.includes(item.id)
              const countdown = formatCountdown(item.expires_at, nowMs)
              return (
                <div
                  key={item.id}
                  className={`flex items-start gap-3 rounded-lg border p-3 transition-colors ${
                    isSelected
                      ? "border-primary bg-accent/40"
                      : "border-border bg-surface hover:bg-muted/40"
                  }`}
                >
                  {item.status === "pending" ? (
                    <input
                      type="checkbox"
                      checked={isChecked}
                      aria-label={`Select ${item.what}`}
                      onChange={(e) => {
                        if (e.target.checked) {
                          setCheckedIds((prev) => [...prev, item.id])
                        } else {
                          setCheckedIds((prev) =>
                            prev.filter((id) => id !== item.id)
                          )
                        }
                      }}
                      className="mt-1 size-4 rounded border-input accent-primary"
                    />
                  ) : null}

                  <button
                    type="button"
                    onClick={() => {
                      setSelectedId(item.id)
                      setEditingContent(false)
                    }}
                    className="min-w-0 flex-1 text-left outline-none"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-sm font-medium">
                        {item.agent_name}
                      </span>
                      <StatusPill
                        status={
                          item.status === "pending"
                            ? "waiting_approval"
                            : item.status === "approved"
                              ? "succeeded"
                              : "failed"
                        }
                      />
                    </div>
                    <p className="mt-1 truncate text-xs text-foreground">
                      {item.what}
                    </p>
                    <div className="mt-2 flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
                      <span>{new Date(item.created_at).toLocaleString()}</span>
                      {countdown ? (
                        <span className="inline-flex items-center gap-1 text-status-warning">
                          <Clock className="size-3" />
                          {countdown}
                        </span>
                      ) : null}
                    </div>
                  </button>
                </div>
              )
            })}
          </div>

          {/* Right detail */}
          <div className="lg:col-span-7">
            {selected ? (
              <Card>
                <CardHeader>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <CardTitle>{selected.what}</CardTitle>
                      <CardDescription>
                        {selected.agent_name} · {selected.action_type}
                      </CardDescription>
                    </div>
                    {selected.status === "pending" ? (
                      <Button
                        size="xs"
                        variant="outline"
                        onClick={selectSimilar}
                      >
                        Select similar
                      </Button>
                    ) : null}
                  </div>
                </CardHeader>

                <CardContent className="flex flex-col gap-5">
                  <div>
                    <h3 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                      Why
                    </h3>
                    <p className="mt-1 text-sm">{selected.why}</p>
                  </div>

                  <div>
                    <h3 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                      Exact content
                    </h3>
                    {editingContent ? (
                      <textarea
                        rows={6}
                        value={draftContent}
                        onChange={(e) => setDraftContent(e.target.value)}
                        aria-label="Edit exact content"
                        className="mt-1 w-full rounded-md border border-input bg-surface p-3 font-mono text-xs text-foreground focus-visible:outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
                      />
                    ) : (
                      <pre className="mt-1 overflow-x-auto whitespace-pre-wrap rounded-lg border border-border bg-surface-subtle p-3 font-mono text-xs">
                        {selected.content}
                      </pre>
                    )}
                  </div>

                  {selected.run_context ? (
                    <div>
                      <h3 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                        Run context
                      </h3>
                      <p className="mt-1 text-sm text-muted-foreground">
                        {selected.run_context}
                      </p>
                    </div>
                  ) : null}

                  {canApprove && selected.status === "pending" ? (
                    <div className="flex flex-wrap items-center gap-2 border-t border-border pt-4">
                      {editingContent ? (
                        <>
                          <Button
                            disabled={busy}
                            onClick={() =>
                              void handleApprove(selected.id, draftContent)
                            }
                          >
                            <Check className="size-4" />
                            Save & approve
                          </Button>
                          <Button
                            variant="outline"
                            onClick={() => setEditingContent(false)}
                          >
                            Cancel edit
                          </Button>
                        </>
                      ) : (
                        <>
                          <Button
                            disabled={busy}
                            onClick={() => void handleApprove(selected.id)}
                          >
                            <Check className="size-4" />
                            Approve
                          </Button>
                          <Button
                            variant="secondary"
                            disabled={busy}
                            onClick={() => {
                              setDraftContent(selected.content)
                              setEditingContent(true)
                            }}
                          >
                            <Pencil className="size-4" />
                            Edit then approve
                          </Button>
                          <Button
                            variant="destructive"
                            disabled={busy}
                            onClick={() => setRejectOpen(true)}
                          >
                            <X className="size-4" />
                            Reject
                          </Button>
                        </>
                      )}
                    </div>
                  ) : null}

                  {/* Decision history */}
                  <div className="border-t border-border pt-4">
                    <h3 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                      Decision history
                    </h3>
                    {selected.decisions && selected.decisions.length > 0 ? (
                      <ul className="mt-2 flex flex-col gap-2">
                        {selected.decisions.map((dec) => (
                          <li
                            key={dec.id}
                            className="flex items-center justify-between rounded-md border border-border p-2.5 text-xs"
                          >
                            <div>
                              <span className="font-medium">{dec.decided_by}</span>
                              {dec.reason ? (
                                <p className="mt-0.5 text-muted-foreground">
                                  Reason: {dec.reason}
                                </p>
                              ) : null}
                            </div>
                            <div className="text-right">
                              <Badge variant="outline">{dec.decision}</Badge>
                              <p className="mt-0.5 text-muted-foreground">
                                {new Date(dec.decided_at).toLocaleString()}
                              </p>
                            </div>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="mt-1 text-xs text-muted-foreground">
                        No decisions recorded yet.
                      </p>
                    )}
                  </div>
                </CardContent>
              </Card>
            ) : null}
          </div>
        </div>
      ) : null}

      {/* Reject with reason modal */}
      <Modal open={rejectOpen} onOpenChange={setRejectOpen}>
        <ModalContent>
          <ModalHeader>
            <ModalTitle>Reject action</ModalTitle>
            <ModalDescription>
              Provide a reason so the team knows why this step was stopped.
            </ModalDescription>
          </ModalHeader>
          <div className="mt-4">
            <Input
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              placeholder="Reason for rejecting..."
              aria-label="Rejection reason"
            />
          </div>
          <ModalFooter>
            <ModalClose render={<Button variant="outline" />}>
              Cancel
            </ModalClose>
            <Button
              variant="destructive"
              disabled={busy || !rejectReason.trim()}
              onClick={() => void handleReject()}
            >
              Reject step
            </Button>
          </ModalFooter>
        </ModalContent>
      </Modal>
    </div>
  )
}
