"use client"

import * as React from "react"
import Link from "next/link"
import {
  AlertTriangle,
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  BookmarkPlus,
  History,
  Plus,
  RotateCcw,
  ShieldAlert,
  Trash2,
} from "lucide-react"
import { useWorkspace } from "@/components/app-shell"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Drawer,
  DrawerBody,
  DrawerClose,
  DrawerContent,
  DrawerDescription,
  DrawerFooter,
  DrawerHeader,
  DrawerTitle,
} from "@/components/ui/drawer"
import { EmptyState } from "@/components/ui/empty-state"
import { Input } from "@/components/ui/input"
import { Select } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { useToast } from "@/components/ui/toast"
import { apiFetch } from "@/lib/api-client"
import type { StepType, WorkflowStep } from "@/components/agent-builder"

interface VersionSummary {
  id: string
  version_number: number
  status: "draft" | "published"
  created_at: string
  published_at?: string | null
  steps: WorkflowStep[]
}

interface AgentDetailPayload {
  id: string
  name: string
  description?: string | null
  status: "draft" | "live" | "paused"
  has_pending_approval: boolean
  published_version?: { version_number: number; steps: WorkflowStep[] } | null
  draft_version?: { version_number: number; steps: WorkflowStep[] } | null
  steps: WorkflowStep[]
}

interface DiffChange {
  step_id: string
  title: string
  change_type: "added" | "removed" | "modified"
  summary: string
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? ""

const stepTypeLabels: Record<StepType, string> = {
  trigger: "Trigger",
  ai_task: "AI task",
  tool_action: "Tool action",
  condition: "Condition",
  human_approval: "Human approval",
  wait: "Wait",
  end: "End",
}

export function AgentEditorView({ agentId }: { agentId: string }) {
  const { toast } = useToast()
  const { role } = useWorkspace()
  const canEdit = role === "owner" || role === "builder" || role === null

  const [loading, setLoading] = React.useState(Boolean(API_BASE_URL))
  const [error, setError] = React.useState<string | null>(
    API_BASE_URL ? null : "Backend API URL is not configured."
  )
  const [agent, setAgent] = React.useState<AgentDetailPayload | null>(null)
  const [name, setName] = React.useState("")
  const [steps, setSteps] = React.useState<WorkflowStep[]>([])
  const [selectedStepId, setSelectedStepId] = React.useState<string | null>(null)
  const [newStepType, setNewStepType] = React.useState<StepType>("ai_task")
  const [busy, setBusy] = React.useState(false)

  const [versionsOpen, setVersionsOpen] = React.useState(false)
  const [versions, setVersions] = React.useState<VersionSummary[]>([])
  const [fromVer, setFromVer] = React.useState<string>("")
  const [toVer, setToVer] = React.useState<string>("")
  const [diffChanges, setDiffChanges] = React.useState<DiffChange[]>([])

  const loadAgent = React.useCallback(async () => {
    if (!API_BASE_URL) {
      setError("Backend API URL is not configured.")
      setLoading(false)
      return
    }
    try {
      const res = await apiFetch(`/agents/${agentId}`)
      if (res.status === 404) {
        setAgent(null)
        setError(null)
        return
      }
      if (!res.ok) {
        setError("Could not load agent details.")
        return
      }
      const data = (await res.json()) as AgentDetailPayload
      setAgent(data)
      setName(data.name)
      setSteps(data.steps ?? [])
      setSelectedStepId((prev) => prev ?? data.steps?.[0]?.id ?? null)
      setError(null)
    } catch {
      setError("Unable to reach the backend API.")
    } finally {
      setLoading(false)
    }
  }, [agentId])

  React.useEffect(() => {
    if (!API_BASE_URL) return
    let active = true
    async function init() {
      await loadAgent()
      if (!active) return
    }
    void init()
    return () => {
      active = false
    }
  }, [loadAgent])

  const loadVersionsAndDiff = async () => {
    setVersionsOpen(true)
    if (!API_BASE_URL) return
    const res = await apiFetch(`/agents/${agentId}/versions`)
    if (res.ok) {
      const list = (await res.json()) as VersionSummary[]
      setVersions(list)
      if (list.length >= 2) {
        const vFrom = String(list[1].version_number)
        const vTo = String(list[0].version_number)
        setFromVer(vFrom)
        setToVer(vTo)
        const dRes = await apiFetch(
          `/agents/${agentId}/versions/diff?from_version=${vFrom}&to_version=${vTo}`
        )
        if (dRes.ok) {
          const dJson = (await dRes.json()) as { changes?: DiffChange[] }
          setDiffChanges(dJson.changes ?? [])
        }
      }
    }
  }

  const fetchDiff = async (vFrom: string, vTo: string) => {
    setFromVer(vFrom)
    setToVer(vTo)
    if (!API_BASE_URL || !vFrom || !vTo) return
    const res = await apiFetch(
      `/agents/${agentId}/versions/diff?from_version=${vFrom}&to_version=${vTo}`
    )
    if (res.ok) {
      const data = (await res.json()) as { changes?: DiffChange[] }
      setDiffChanges(data.changes ?? [])
    }
  }

  const handleSaveDraft = async () => {
    if (!API_BASE_URL) return
    setBusy(true)
    try {
      const res = await apiFetch(`/agents/${agentId}`, {
        method: "PUT",
        body: JSON.stringify({ name, steps }),
      })
      if (!res.ok) {
        const errBody = (await res.json().catch(() => null)) as {
          detail?: string | { message?: string }
        } | null
        const msg =
          typeof errBody?.detail === "string"
            ? errBody.detail
            : errBody?.detail?.message || "Could not save draft."
        toast({ title: "Save blocked", description: msg, variant: "error" })
        return
      }
      toast({ title: "Draft saved", variant: "success" })
      await loadAgent()
    } finally {
      setBusy(false)
    }
  }

  const handlePublish = async () => {
    if (!API_BASE_URL) return
    setBusy(true)
    try {
      const res = await apiFetch(`/agents/${agentId}/publish`, {
        method: "POST",
      })
      if (!res.ok) {
        toast({ title: "Could not publish", variant: "error" })
        return
      }
      toast({ title: "Agent published", variant: "success" })
      await loadAgent()
    } finally {
      setBusy(false)
    }
  }

  const handleRollback = async (versionNumber: number) => {
    if (!API_BASE_URL) return
    setBusy(true)
    try {
      const res = await apiFetch(
        `/agents/${agentId}/rollback/${versionNumber}`,
        { method: "POST" }
      )
      if (!res.ok) {
        const errBody = (await res.json().catch(() => null)) as {
          detail?: string
        } | null
        toast({
          title: "Rollback blocked",
          description: errBody?.detail || "Could not roll back.",
          variant: "error",
        })
        return
      }
      toast({
        title: `Rolled back to v${versionNumber}`,
        description: "Created a new published version.",
        variant: "success",
      })
      setVersionsOpen(false)
      await loadAgent()
    } finally {
      setBusy(false)
    }
  }

  const handleSaveAsTemplate = async () => {
    if (!agent) return
    setBusy(true)
    try {
      const res = await apiFetch(`/agents/${agentId}/save-as-template`, {
        method: "POST",
        body: JSON.stringify({}),
      })
      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        toast({
          title: "Save as template failed",
          description: err.detail || "Could not save agent as template.",
          variant: "error",
        })
        return
      }
      toast({
        title: "Saved as template",
        description:
          "Connection IDs and secrets were stripped into placeholders for reuse.",
        variant: "success",
      })
    } finally {
      setBusy(false)
    }
  }

  const selectedStep = steps.find((s) => s.id === selectedStepId) ?? null
  const editBlocked = Boolean(agent?.has_pending_approval) || !canEdit

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Link href="/agents">
            <Button variant="outline" size="sm">
              <ArrowLeft className="size-4" />
              Agents
            </Button>
          </Link>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight">
              {agent?.name || "Edit agent"}
            </h1>
            {agent?.published_version ? (
              <Badge variant="accent">
                Published v{agent.published_version.version_number}
              </Badge>
            ) : null}
            {agent?.draft_version ? (
              <Badge variant="outline">
                Draft v{agent.draft_version.version_number}
              </Badge>
            ) : null}
          </div>
        </div>

        {agent ? (
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => void loadVersionsAndDiff()}
            >
              <History className="size-4" />
              Versions &amp; diff
            </Button>
            {canEdit ? (
              <Button
                variant="outline"
                size="sm"
                disabled={busy}
                onClick={() => void handleSaveAsTemplate()}
              >
                <BookmarkPlus className="size-4" />
                Save as template
              </Button>
            ) : null}
            <Button
              variant="secondary"
              size="sm"
              disabled={busy || editBlocked}
              onClick={() => void handleSaveDraft()}
            >
              Save draft
            </Button>
            <Button
              size="sm"
              disabled={busy || editBlocked}
              onClick={() => void handlePublish()}
            >
              Publish
            </Button>
          </div>
        ) : null}
      </div>

      {agent?.has_pending_approval ? (
        <Card className="border-status-warning-border bg-status-warning-bg">
          <CardContent className="flex items-center justify-between gap-3 pt-4">
            <div className="flex items-center gap-2 text-sm text-status-warning">
              <ShieldAlert className="size-4 shrink-0" />
              <span>
                Editing and rollback are blocked while a run of this agent is waiting for human approval.
              </span>
            </div>
            <Link href="/approvals">
              <Button size="sm" variant="outline">
                Open Approvals
              </Button>
            </Link>
          </CardContent>
        </Card>
      ) : null}

      {loading ? <Skeleton className="h-64 w-full" /> : null}

      {!loading && error ? (
        <EmptyState
          icon={<AlertTriangle className="size-5" />}
          title="Could not load agent"
          description={error}
          action={
            <Button variant="outline" onClick={() => void loadAgent()}>
              Retry
            </Button>
          }
        />
      ) : null}

      {!loading && !error && agent ? (
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-7">
            <CardHeader>
              <CardTitle>Step list</CardTitle>
              <CardDescription>
                Active draft or published workflow steps.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <Input
                value={name}
                disabled={editBlocked}
                onChange={(e) => setName(e.target.value)}
                aria-label="Agent name"
              />
              <ol className="flex flex-col gap-2">
                {steps.map((step, idx) => (
                  <li
                    key={step.id}
                    className={`flex items-center justify-between gap-2 rounded-lg border p-3 ${
                      step.id === selectedStepId
                        ? "border-primary bg-accent/40"
                        : "border-border"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => setSelectedStepId(step.id)}
                      className="min-w-0 flex-1 text-left"
                    >
                      <span className="text-sm font-medium">
                        {idx + 1}. {step.title}
                      </span>
                      <Badge variant="outline" className="ml-2">
                        {stepTypeLabels[step.type]}
                      </Badge>
                    </button>
                    {!editBlocked ? (
                      <div className="flex items-center gap-1">
                        <Button
                          size="icon-xs"
                          variant="ghost"
                          disabled={idx === 0}
                          onClick={() => {
                            const copy = [...steps]
                            const [item] = copy.splice(idx, 1)
                            copy.splice(idx - 1, 0, item)
                            setSteps(copy)
                          }}
                          aria-label="Move up"
                        >
                          <ArrowUp className="size-3.5" />
                        </Button>
                        <Button
                          size="icon-xs"
                          variant="ghost"
                          disabled={idx === steps.length - 1}
                          onClick={() => {
                            const copy = [...steps]
                            const [item] = copy.splice(idx, 1)
                            copy.splice(idx + 1, 0, item)
                            setSteps(copy)
                          }}
                          aria-label="Move down"
                        >
                          <ArrowDown className="size-3.5" />
                        </Button>
                        <Button
                          size="icon-xs"
                          variant="ghost"
                          onClick={() =>
                            setSteps((prev) => prev.filter((s) => s.id !== step.id))
                          }
                          aria-label="Delete step"
                        >
                          <Trash2 className="size-3.5 text-destructive" />
                        </Button>
                      </div>
                    ) : null}
                  </li>
                ))}
              </ol>

              {!editBlocked ? (
                <div className="flex items-center gap-2 border-t border-border pt-3">
                  <Select
                    aria-label="Step type"
                    value={newStepType}
                    onChange={(e) => setNewStepType(e.target.value as StepType)}
                    options={(Object.keys(stepTypeLabels) as StepType[]).map(
                      (k) => ({ value: k, label: stepTypeLabels[k] })
                    )}
                  />
                  <Button
                    variant="outline"
                    onClick={() =>
                      setSteps((prev) => [
                        ...prev,
                        {
                          id: `step_${Date.now()}`,
                          type: newStepType,
                          title: stepTypeLabels[newStepType],
                          instructions: "",
                          requires_approval: newStepType === "tool_action",
                        },
                      ])
                    }
                  >
                    <Plus className="size-4" />
                    Add step
                  </Button>
                </div>
              ) : null}
            </CardContent>
          </Card>

          <Card className="lg:col-span-5">
            <CardHeader>
              <CardTitle>Step details</CardTitle>
            </CardHeader>
            <CardContent>
              {!selectedStep ? (
                <p className="text-sm text-muted-foreground">
                  Select a step to view or edit its details.
                </p>
              ) : (
                <div className="flex flex-col gap-3">
                  <Input
                    value={selectedStep.title}
                    disabled={editBlocked}
                    onChange={(e) =>
                      setSteps((prev) =>
                        prev.map((s) =>
                          s.id === selectedStep.id
                            ? { ...s, title: e.target.value }
                            : s
                        )
                      )
                    }
                    aria-label="Step title"
                  />
                  <textarea
                    rows={4}
                    disabled={editBlocked}
                    value={selectedStep.instructions ?? ""}
                    onChange={(e) =>
                      setSteps((prev) =>
                        prev.map((s) =>
                          s.id === selectedStep.id
                            ? { ...s, instructions: e.target.value }
                            : s
                        )
                      )
                    }
                    className="w-full rounded-md border border-input bg-surface p-2.5 text-sm"
                  />
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* Versions & Diff Drawer */}
      <Drawer open={versionsOpen} onOpenChange={setVersionsOpen}>
        <DrawerContent className="max-w-lg">
          <DrawerHeader>
            <DrawerTitle>Version history &amp; diff</DrawerTitle>
            <DrawerDescription>
              Compare versions or roll back (creates a new version; old versions stay immutable).
            </DrawerDescription>
          </DrawerHeader>
          <DrawerBody className="flex flex-col gap-5">
            <ul className="flex flex-col gap-2">
              {versions.map((v) => (
                <li
                  key={v.id}
                  className="flex items-center justify-between rounded-lg border border-border p-3"
                >
                  <div>
                    <p className="text-sm font-medium">
                      Version {v.version_number}{" "}
                      <Badge variant={v.status === "published" ? "accent" : "outline"}>
                        {v.status}
                      </Badge>
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {new Date(v.created_at).toLocaleString()}
                    </p>
                  </div>
                  <Button
                    size="xs"
                    variant="outline"
                    disabled={busy || editBlocked}
                    onClick={() => void handleRollback(v.version_number)}
                  >
                    <RotateCcw className="size-3" />
                    Roll back
                  </Button>
                </li>
              ))}
            </ul>

            {versions.length >= 2 ? (
              <div className="border-t border-border pt-4">
                <p className="text-sm font-medium">Compare versions</p>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <Select
                    aria-label="From version"
                    value={fromVer}
                    onChange={(e) => void fetchDiff(e.target.value, toVer)}
                    options={versions.map((v) => ({
                      value: String(v.version_number),
                      label: `From v${v.version_number}`,
                    }))}
                  />
                  <Select
                    aria-label="To version"
                    value={toVer}
                    onChange={(e) => void fetchDiff(fromVer, e.target.value)}
                    options={versions.map((v) => ({
                      value: String(v.version_number),
                      label: `To v${v.version_number}`,
                    }))}
                  />
                </div>
                <div className="mt-3 flex flex-col gap-2">
                  {diffChanges.length === 0 ? (
                    <p className="text-xs text-muted-foreground">
                      No step differences between these versions.
                    </p>
                  ) : (
                    diffChanges.map((c) => (
                      <div
                        key={`${c.change_type}-${c.step_id}`}
                        className="rounded-md border border-border p-2.5 text-xs"
                      >
                        <Badge variant="outline" className="mr-2">
                          {c.change_type}
                        </Badge>
                        <span>{c.summary}</span>
                      </div>
                    ))
                  )}
                </div>
              </div>
            ) : null}
          </DrawerBody>
          <DrawerFooter>
            <DrawerClose render={<Button variant="outline" />}>
              Close
            </DrawerClose>
          </DrawerFooter>
        </DrawerContent>
      </Drawer>
    </div>
  )
}
