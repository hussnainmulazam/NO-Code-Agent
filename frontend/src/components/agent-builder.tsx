"use client"

import * as React from "react"
import Link from "next/link"
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  History,
  Play,
  Plus,
  ShieldAlert,
  Sparkles,
  Trash2,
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
import { StatusPill, type RunStatus } from "@/components/ui/status-pill"
import { useToast } from "@/components/ui/toast"
import { apiFetch } from "@/lib/api-client"

export type StepType =
  | "trigger"
  | "ai_task"
  | "tool_action"
  | "condition"
  | "human_approval"
  | "wait"
  | "end"

export interface WorkflowStep {
  id: string
  type: StepType
  title: string
  instructions: string
  tool_name?: string
  requires_approval: boolean
  sends_or_spends?: boolean
}

interface TestStepOutput {
  step_id: string
  title: string
  status: RunStatus
  output?: string
  error?: string
}

interface AgentVersionItem {
  id: string
  version_number: number
  status: string
  created_at: string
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

const riskyTools = new Set(["email_send", "http_post", "payment_send"])

function isStepRisky(step: WorkflowStep): boolean {
  if (step.sends_or_spends) return true
  if (step.type === "tool_action" && step.tool_name && riskyTools.has(step.tool_name)) {
    return true
  }
  return false
}

function validateWorkflowPlain(name: string, steps: WorkflowStep[]): string[] {
  const errors: string[] = []
  if (!name.trim()) {
    errors.push("Give your agent a clear name.")
  }
  if (steps.length === 0) {
    errors.push("Add at least one step to the workflow.")
    return errors
  }
  if (steps[0].type !== "trigger") {
    errors.push("Start the workflow with a Trigger step.")
  }
  if (steps[steps.length - 1].type !== "end") {
    errors.push("Finish the workflow with an End step.")
  }
  steps.forEach((step, idx) => {
    if (!step.title.trim()) {
      errors.push(`Step ${idx + 1} needs a title.`)
    }
    if (
      (step.type === "ai_task" || step.type === "condition") &&
      !step.instructions.trim()
    ) {
      errors.push(
        `Step ${idx + 1} (${step.title || stepTypeLabels[step.type]}) needs instructions.`
      )
    }
  })
  return errors
}

export function AgentBuilder() {
  const { toast } = useToast()

  const [mode, setMode] = React.useState<"describe" | "editor">("describe")
  const [jobPrompt, setJobPrompt] = React.useState("")
  const [proposing, setProposing] = React.useState(false)
  const [proposeError, setProposeError] = React.useState<string | null>(null)

  const [agentId, setAgentId] = React.useState<string | null>(null)
  const [agentName, setAgentName] = React.useState("")
  const [steps, setSteps] = React.useState<WorkflowStep[]>([])
  const [selectedStepId, setSelectedStepId] = React.useState<string | null>(null)
  const [newStepType, setNewStepType] = React.useState<StepType>("ai_task")
  const [validationErrors, setValidationErrors] = React.useState<string[]>([])

  const [sampleInput, setSampleInput] = React.useState("")
  const [testing, setTesting] = React.useState(false)
  const [testError, setTestError] = React.useState<string | null>(null)
  const [testOutputs, setTestOutputs] = React.useState<TestStepOutput[]>([])

  const [saving, setSaving] = React.useState(false)
  const [publishing, setPublishing] = React.useState(false)
  const [versionsOpen, setVersionsOpen] = React.useState(false)
  const [loadingVersions, setLoadingVersions] = React.useState(false)
  const [versionsError, setVersionsError] = React.useState<string | null>(null)
  const [versions, setVersions] = React.useState<AgentVersionItem[]>([])

  const selectedStep = steps.find((s) => s.id === selectedStepId) ?? null

  const handlePropose = async () => {
    if (!jobPrompt.trim()) {
      setProposeError("Describe what you want the agent to do first.")
      return
    }
    if (!API_BASE_URL) {
      setProposeError("Backend API URL is not configured.")
      return
    }
    setProposing(true)
    setProposeError(null)
    try {
      const res = await apiFetch("/agents/propose", {
        method: "POST",
        body: JSON.stringify({ prompt: jobPrompt }),
      })
      if (!res.ok) {
        setProposeError("Could not generate a workflow from your description.")
        return
      }
      const data = (await res.json()) as {
        name?: string
        steps?: WorkflowStep[]
      }
      setAgentName(data.name ?? "")
      const proposed = Array.isArray(data.steps) ? data.steps : []
      setSteps(
        proposed.map((s) => ({
          ...s,
          requires_approval: isStepRisky(s) ? true : Boolean(s.requires_approval),
        }))
      )
      setSelectedStepId(proposed[0]?.id ?? null)
      setMode("editor")
    } catch {
      setProposeError("Unable to reach the backend API.")
    } finally {
      setProposing(false)
    }
  }

  const handleStartBlank = () => {
    const initial: WorkflowStep[] = [
      {
        id: `step-${Date.now()}-1`,
        type: "trigger",
        title: "Manual trigger",
        instructions: "",
        requires_approval: false,
      },
      {
        id: `step-${Date.now()}-2`,
        type: "end",
        title: "Finish run",
        instructions: "",
        requires_approval: false,
      },
    ]
    setSteps(initial)
    setSelectedStepId(initial[0].id)
    setMode("editor")
  }

  const handleAddStep = () => {
    const isRiskyDefault = newStepType === "tool_action" || newStepType === "human_approval"
    const created: WorkflowStep = {
      id: `step-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      type: newStepType,
      title: stepTypeLabels[newStepType],
      instructions: "",
      tool_name: newStepType === "tool_action" ? "email_send" : undefined,
      requires_approval: isRiskyDefault,
      sends_or_spends: newStepType === "tool_action",
    }
    setSteps((prev) => [...prev, created])
    setSelectedStepId(created.id)
  }

  const handleMoveStep = (index: number, direction: -1 | 1) => {
    const target = index + direction
    if (target < 0 || target >= steps.length) return
    setSteps((prev) => {
      const copy = [...prev]
      const [item] = copy.splice(index, 1)
      copy.splice(target, 0, item)
      return copy
    })
  }

  const handleDeleteStep = (id: string) => {
    setSteps((prev) => prev.filter((s) => s.id !== id))
    if (selectedStepId === id) {
      setSelectedStepId(null)
    }
  }

  const updateSelectedStep = (patch: Partial<WorkflowStep>) => {
    if (!selectedStepId) return
    setSteps((prev) =>
      prev.map((step) => {
        if (step.id !== selectedStepId) return step
        const next = { ...step, ...patch }
        if (patch.tool_name && riskyTools.has(patch.tool_name)) {
          next.sends_or_spends = true
          if (patch.requires_approval === undefined) {
            next.requires_approval = true
          }
        }
        return next
      })
    )
  }

  const handleSaveDraft = async (): Promise<string | null> => {
    const errs = validateWorkflowPlain(agentName, steps)
    setValidationErrors(errs)
    if (errs.length > 0) return null

    if (!API_BASE_URL) {
      toast({
        title: "Backend API not configured",
        description: "Set NEXT_PUBLIC_API_URL to save drafts.",
        variant: "error",
      })
      return null
    }
    setSaving(true)
    try {
      const path = agentId ? `/agents/${agentId}` : "/agents"
      const res = await apiFetch(path, {
        method: agentId ? "PUT" : "POST",
        body: JSON.stringify({ name: agentName, steps }),
      })
      if (!res.ok) {
        const body = (await res.json().catch(() => null)) as {
          detail?: string
        } | null
        toast({
          title: "Could not save draft",
          description: body?.detail || "Check the workflow steps and try again.",
          variant: "error",
        })
        return null
      }
      const saved = (await res.json()) as { id: string }
      setAgentId(saved.id)
      toast({
        title: "Draft saved",
        description: "Your workflow changes are saved.",
        variant: "success",
      })
      return saved.id
    } catch {
      toast({
        title: "Network error",
        description: "Unable to reach the backend API.",
        variant: "error",
      })
      return null
    } finally {
      setSaving(false)
    }
  }

  const handlePublish = async () => {
    const errs = validateWorkflowPlain(agentName, steps)
    setValidationErrors(errs)
    if (errs.length > 0) return

    const id = agentId ?? (await handleSaveDraft())
    if (!id || !API_BASE_URL) return

    setPublishing(true)
    try {
      const res = await apiFetch(`/agents/${id}/publish`, {
        method: "POST",
      })
      if (!res.ok) {
        toast({
          title: "Could not publish agent",
          description: "Resolve validation issues and try again.",
          variant: "error",
        })
        return
      }
      toast({
        title: "Agent published",
        description: `${agentName} is now live.`,
        variant: "success",
      })
    } catch {
      toast({
        title: "Network error",
        description: "Unable to reach the backend API.",
        variant: "error",
      })
    } finally {
      setPublishing(false)
    }
  }

  const handleTestRun = async () => {
    const errs = validateWorkflowPlain(agentName, steps)
    setValidationErrors(errs)
    if (errs.length > 0) return

    if (!API_BASE_URL) {
      setTestError("Backend API URL is not configured.")
      return
    }
    setTesting(true)
    setTestError(null)
    try {
      const res = await apiFetch("/runs/test", {
        method: "POST",
        body: JSON.stringify({
          agent_id: agentId,
          steps,
          sample_input: sampleInput,
        }),
      })
      if (!res.ok) {
        setTestError("Test run failed to start.")
        return
      }
      const data = (await res.json()) as { steps?: TestStepOutput[] }
      setTestOutputs(Array.isArray(data.steps) ? data.steps : [])
    } catch {
      setTestError("Unable to reach the backend API.")
    } finally {
      setTesting(false)
    }
  }

  const openVersions = async () => {
    setVersionsOpen(true)
    if (!agentId || !API_BASE_URL) return
    setLoadingVersions(true)
    setVersionsError(null)
    try {
      const res = await apiFetch(`/agents/${agentId}/versions`)
      if (!res.ok) {
        setVersionsError("Could not load version history.")
        return
      }
      const data = (await res.json()) as AgentVersionItem[]
      setVersions(Array.isArray(data) ? data : [])
    } catch {
      setVersionsError("Unable to reach the backend API.")
    } finally {
      setLoadingVersions(false)
    }
  }

  if (mode === "describe") {
    return (
      <div className="mx-auto flex max-w-2xl flex-col gap-6 py-6">
        <div className="flex items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              Create an agent
            </h1>
            <p className="text-sm text-muted-foreground">
              Describe what you want done in plain language, then review and edit every step.
            </p>
          </div>
          <Link href="/agents">
            <Button variant="outline">Back to Agents</Button>
          </Link>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Describe the job</CardTitle>
            <CardDescription>
              Mention what triggers the agent, what tools it uses, and when a person should approve.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <textarea
              rows={5}
              value={jobPrompt}
              onChange={(e) => setJobPrompt(e.target.value)}
              placeholder="Example: When a new invoice email arrives, extract the amount and vendor, ask finance to approve if it matches, then add a row to Google Sheets."
              aria-label="Describe the job"
              className="w-full rounded-md border border-input bg-surface p-3 text-sm text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
            />
            {proposeError ? (
              <p role="alert" className="text-sm text-status-danger">
                {proposeError}
              </p>
            ) : null}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Button
                variant="outline"
                onClick={handleStartBlank}
                disabled={proposing}
              >
                Build steps manually
              </Button>
              <Button onClick={() => void handlePropose()} disabled={proposing}>
                <Sparkles className="size-4" />
                {proposing ? "Generating steps..." : "Generate workflow"}
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    )
  }

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-1 flex-wrap items-center gap-3">
          <div className="w-full max-w-xs">
            <Input
              value={agentName}
              onChange={(e) => setAgentName(e.target.value)}
              placeholder="Agent name"
              aria-label="Agent name"
            />
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setMode("describe")}
          >
            Describe job
          </Button>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/docs"
            className="text-xs font-medium text-primary hover:underline"
          >
            Docs
          </Link>
          <Button variant="outline" size="sm" onClick={() => void openVersions()}>
            <History className="size-4" />
            Versions
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={saving}
            onClick={() => void handleSaveDraft()}
          >
            {saving ? "Saving..." : "Save draft"}
          </Button>
          <Button
            size="sm"
            disabled={publishing}
            onClick={() => void handlePublish()}
          >
            {publishing ? "Publishing..." : "Publish"}
          </Button>
        </div>
      </div>

      {/* Plain-word validation errors */}
      {validationErrors.length > 0 ? (
        <Card className="border-status-danger-border bg-status-danger-bg">
          <CardContent className="pt-4">
            <p className="text-sm font-medium text-status-danger">
              Fix these items before running or publishing:
            </p>
            <ul className="mt-1 list-disc pl-5 text-sm text-status-danger">
              {validationErrors.map((err) => (
                <li key={err}>{err}</li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      {/* 3-column builder workspace */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Step list */}
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Workflow steps</CardTitle>
            <CardDescription>
              Add, reorder, or select a step to edit its settings.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {steps.length === 0 ? (
              <EmptyState
                title="No steps yet"
                description="Add a Trigger step to start your workflow."
              />
            ) : (
              <ol className="flex flex-col gap-2">
                {steps.map((step, index) => {
                  const risky = isStepRisky(step)
                  const isSelected = step.id === selectedStepId
                  return (
                    <li
                      key={step.id}
                      className={`flex items-center justify-between gap-2 rounded-lg border p-3 transition-colors ${
                        isSelected
                          ? "border-primary bg-accent/40"
                          : "border-border bg-surface hover:bg-muted/40"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => setSelectedStepId(step.id)}
                        className="min-w-0 flex-1 text-left outline-none"
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-medium">
                            {index + 1}. {step.title || stepTypeLabels[step.type]}
                          </span>
                          <Badge variant="outline">
                            {stepTypeLabels[step.type]}
                          </Badge>
                          {risky ? (
                            <span className="inline-flex items-center gap-1 rounded-full border border-status-warning-border bg-status-warning-bg px-2 py-0.5 text-[11px] font-medium text-status-warning">
                              <ShieldAlert className="size-3" />
                              Sends or spends
                            </span>
                          ) : null}
                        </div>
                        {step.requires_approval ? (
                          <p className="mt-1 text-xs text-muted-foreground">
                            Pauses for human approval
                          </p>
                        ) : null}
                      </button>

                      <div className="flex shrink-0 items-center gap-1">
                        <Button
                          size="icon-xs"
                          variant="ghost"
                          disabled={index === 0}
                          onClick={() => handleMoveStep(index, -1)}
                          aria-label={`Move step ${index + 1} up`}
                        >
                          <ArrowUp className="size-3.5" />
                        </Button>
                        <Button
                          size="icon-xs"
                          variant="ghost"
                          disabled={index === steps.length - 1}
                          onClick={() => handleMoveStep(index, 1)}
                          aria-label={`Move step ${index + 1} down`}
                        >
                          <ArrowDown className="size-3.5" />
                        </Button>
                        <Button
                          size="icon-xs"
                          variant="ghost"
                          onClick={() => handleDeleteStep(step.id)}
                          aria-label={`Delete step ${index + 1}`}
                        >
                          <Trash2 className="size-3.5 text-destructive" />
                        </Button>
                      </div>
                    </li>
                  )
                })}
              </ol>
            )}

            <div className="mt-2 flex items-center gap-2 border-t border-border pt-3">
              <Select
                aria-label="Step type to add"
                value={newStepType}
                onChange={(e) => setNewStepType(e.target.value as StepType)}
                options={(Object.keys(stepTypeLabels) as StepType[]).map(
                  (key) => ({
                    value: key,
                    label: stepTypeLabels[key],
                  })
                )}
              />
              <Button variant="outline" onClick={handleAddStep}>
                <Plus className="size-4" />
                Add step
              </Button>
            </div>
          </CardContent>
        </Card>

        {/* Step settings side panel */}
        <Card className="lg:col-span-3">
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <CardTitle>Step settings</CardTitle>
              {selectedStep ? (
                <Link
                  href={`/docs/steps/${selectedStep.type.replace("_", "-")}`}
                  className="text-xs font-medium text-primary hover:underline"
                >
                  Step help
                </Link>
              ) : null}
            </div>
            <CardDescription>
              Configure the selected step.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {!selectedStep ? (
              <p className="text-sm text-muted-foreground">
                Select a step from the list to edit its settings.
              </p>
            ) : (
              <div className="flex flex-col gap-4">
                <div className="flex flex-col gap-1.5">
                  <label htmlFor="step-title" className="text-sm font-medium">
                    Title
                  </label>
                  <Input
                    id="step-title"
                    value={selectedStep.title}
                    onChange={(e) =>
                      updateSelectedStep({ title: e.target.value })
                    }
                  />
                </div>

                {selectedStep.type === "tool_action" ? (
                  <div className="flex flex-col gap-1.5">
                    <label htmlFor="step-tool" className="text-sm font-medium">
                      Tool
                    </label>
                    <Select
                      id="step-tool"
                      value={selectedStep.tool_name ?? "email_send"}
                      onChange={(e) =>
                        updateSelectedStep({ tool_name: e.target.value })
                      }
                      options={[
                        { value: "gmail_read", label: "Gmail read" },
                        { value: "email_send", label: "Email send (external)" },
                        { value: "sheets_append", label: "Google Sheets append" },
                        { value: "http_post", label: "HTTP request (external)" },
                      ]}
                    />
                  </div>
                ) : null}

                <div className="flex flex-col gap-1.5">
                  <label
                    htmlFor="step-instructions"
                    className="text-sm font-medium"
                  >
                    Instructions
                  </label>
                  <textarea
                    id="step-instructions"
                    rows={4}
                    value={selectedStep.instructions}
                    onChange={(e) =>
                      updateSelectedStep({ instructions: e.target.value })
                    }
                    placeholder="Describe what this step should do..."
                    className="w-full rounded-md border border-input bg-surface p-2.5 text-sm text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
                  />
                </div>

                <label className="flex items-start gap-2.5 text-sm">
                  <input
                    type="checkbox"
                    checked={selectedStep.requires_approval}
                    onChange={(e) =>
                      updateSelectedStep({
                        requires_approval: e.target.checked,
                      })
                    }
                    className="mt-0.5 size-4 rounded border-input accent-primary"
                  />
                  <span>
                    <span className="font-medium">Require human approval</span>
                    <span className="block text-xs text-muted-foreground">
                      Pause and ask an approver before running this step.{" "}
                      <Link
                        href="/docs/approvals"
                        className="text-primary hover:underline"
                      >
                        How approvals work
                      </Link>
                    </span>
                  </span>
                </label>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Right panel: Test run */}
        <Card className="lg:col-span-4">
          <CardHeader>
            <CardTitle>Test run</CardTitle>
            <CardDescription>
              Run with sample input and inspect each step output.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <div className="flex flex-col gap-1.5">
              <label htmlFor="sample-input" className="text-sm font-medium">
                Sample input
              </label>
              <textarea
                id="sample-input"
                rows={4}
                value={sampleInput}
                onChange={(e) => setSampleInput(e.target.value)}
                placeholder='{"subject": "Invoice #1042", "from": "vendor@example.com"}'
                className="w-full rounded-md border border-input bg-surface p-2.5 font-mono text-xs text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
              />
            </div>

            <Button onClick={() => void handleTestRun()} disabled={testing}>
              <Play className="size-4" />
              {testing ? "Running test..." : "Run test"}
            </Button>

            {testing ? (
              <div className="flex flex-col gap-2">
                <Skeleton className="h-12 w-full" />
                <Skeleton className="h-12 w-full" />
              </div>
            ) : null}

            {!testing && testError ? (
              <EmptyState
                icon={<AlertTriangle className="size-5" />}
                title="Test run failed"
                description={testError}
                action={
                  <Button variant="outline" size="sm" onClick={() => void handleTestRun()}>
                    Retry
                  </Button>
                }
              />
            ) : null}

            {!testing && !testError && testOutputs.length > 0 ? (
              <div className="flex flex-col gap-2">
                {testOutputs.map((out) => (
                  <div
                    key={out.step_id}
                    className="rounded-lg border border-border bg-surface-subtle/50 p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium">{out.title}</span>
                      <StatusPill status={out.status} />
                    </div>
                    {out.output ? (
                      <pre className="mt-2 overflow-x-auto font-mono text-xs text-muted-foreground">
                        {out.output}
                      </pre>
                    ) : null}
                    {out.error ? (
                      <p className="mt-1 text-xs text-status-danger">
                        {out.error}
                      </p>
                    ) : null}
                  </div>
                ))}
              </div>
            ) : null}
          </CardContent>
        </Card>
      </div>

      {/* Version history drawer */}
      <Drawer open={versionsOpen} onOpenChange={setVersionsOpen}>
        <DrawerContent>
          <DrawerHeader>
            <DrawerTitle>Version history</DrawerTitle>
            <DrawerDescription>
              Draft and published versions for this agent.
            </DrawerDescription>
          </DrawerHeader>
          <DrawerBody>
            {!agentId ? (
              <EmptyState
                title="No saved versions yet"
                description="Save a draft first to start tracking versions."
              />
            ) : loadingVersions ? (
              <div className="flex flex-col gap-2">
                <Skeleton className="h-14 w-full" />
                <Skeleton className="h-14 w-full" />
              </div>
            ) : versionsError ? (
              <EmptyState
                icon={<AlertTriangle className="size-5" />}
                title="Could not load versions"
                description={versionsError}
                action={
                  <Button variant="outline" size="sm" onClick={() => void openVersions()}>
                    Retry
                  </Button>
                }
              />
            ) : versions.length === 0 ? (
              <EmptyState
                title="No versions recorded"
                description="Save a draft or publish to create a version."
              />
            ) : (
              <ul className="flex flex-col gap-2">
                {versions.map((v) => (
                  <li
                    key={v.id}
                    className="flex items-center justify-between rounded-lg border border-border p-3"
                  >
                    <div>
                      <p className="text-sm font-medium">
                        Version {v.version_number}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {new Date(v.created_at).toLocaleString()}
                      </p>
                    </div>
                    <Badge variant={v.status === "published" ? "accent" : "outline"}>
                      {v.status}
                    </Badge>
                  </li>
                ))}
              </ul>
            )}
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
