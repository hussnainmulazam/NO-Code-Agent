"use client"

import * as React from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { AlertTriangle, Eye, LayoutGrid, Plug, ShieldAlert, ShieldCheck } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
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
import { Skeleton } from "@/components/ui/skeleton"
import { useToast } from "@/components/ui/toast"
import { useWorkspace } from "@/components/app-shell"
import { apiFetch } from "@/lib/api-client"

export interface TemplatePlaceholder {
  key: string
  label: string
  step_id?: string | null
}

export interface TemplateStepPreview {
  id?: string
  type: string
  title: string
  description?: string
  tool_name?: string | null
  requires_approval?: boolean
}

export interface TemplateItem {
  id: string
  slug?: string
  name: string
  description: string
  category?: string
  required_connections?: string[]
  risk_level?: "low" | "medium" | "high"
  placeholders?: TemplatePlaceholder[]
  steps: TemplateStepPreview[]
}

function riskBadgeVariant(risk?: string): "outline" | "accent" | "default" {
  if (risk === "high") return "accent"
  if (risk === "medium") return "default"
  return "outline"
}

function riskLabel(risk?: string): string {
  if (risk === "high") return "High risk"
  if (risk === "medium") return "Medium risk"
  return "Low risk"
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? ""

export function TemplatesView() {
  const router = useRouter()
  const { toast } = useToast()
  const { role } = useWorkspace()
  const canBuild = role === "owner" || role === "builder"

  const [loading, setLoading] = React.useState(Boolean(API_BASE_URL))
  const [error, setError] = React.useState<string | null>(
    API_BASE_URL ? null : "Backend API URL is not configured."
  )
  const [templates, setTemplates] = React.useState<TemplateItem[]>([])
  const [previewTemplate, setPreviewTemplate] =
    React.useState<TemplateItem | null>(null)
  const [placeholderValues, setPlaceholderValues] = React.useState<
    Record<string, string>
  >({})
  const [usingId, setUsingId] = React.useState<string | null>(null)

  const fetchTemplates = React.useCallback(async () => {
    if (!API_BASE_URL) {
      setError("Backend API URL is not configured.")
      setLoading(false)
      return
    }
    try {
      const res = await apiFetch("/templates")
      if (!res.ok) {
        setError("Could not load templates from the API.")
        return
      }
      const data = (await res.json()) as TemplateItem[]
      setTemplates(Array.isArray(data) ? data : [])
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
      await fetchTemplates()
      if (!active) return
    }
    void init()
    return () => {
      active = false
    }
  }, [fetchTemplates])

  const handleRetry = () => {
    setLoading(true)
    setError(null)
    void fetchTemplates()
  }

  const handleUseTemplate = async (template: TemplateItem) => {
    if (!API_BASE_URL) return
    setUsingId(template.id)
    try {
      const filled = Object.fromEntries(
        Object.entries(placeholderValues).filter(([, val]) => val.trim() !== "")
      )
      const res = await apiFetch(`/templates/${template.id}/use`, {
        method: "POST",
        body: JSON.stringify(
          Object.keys(filled).length > 0 ? { placeholder_values: filled } : {}
        ),
      })
      if (!res.ok) {
        toast({
          title: "Could not create agent from template",
          description: "Please try again.",
          variant: "error",
        })
        return
      }
      toast({
        title: "Template copied",
        description: `${template.name} was added to your agents as a draft.`,
        variant: "success",
      })
      setPreviewTemplate(null)
      router.push("/agents")
    } catch {
      toast({
        title: "Network error",
        description: "Unable to reach the backend API.",
        variant: "error",
      })
    } finally {
      setUsingId(null)
    }
  }

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Templates</h1>
          <p className="text-sm text-muted-foreground">
            Start with a pre-built approval-first workflow and customize its steps.
          </p>
        </div>
        <Link href="/agents">
          <Button variant="outline">Back to Agents</Button>
        </Link>
      </div>

      {/* Loading skeleton */}
      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Skeleton className="h-48 w-full" />
          <Skeleton className="h-48 w-full" />
          <Skeleton className="h-48 w-full" />
        </div>
      ) : null}

      {/* Error state */}
      {!loading && error ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<AlertTriangle className="size-5" />}
              title="Could not load templates"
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
      {!loading && !error && templates.length === 0 ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<LayoutGrid className="size-5" />}
              title="No templates available"
              description="Create a custom agent from scratch in plain language."
              action={
                <Link href="/agents">
                  <Button>Go to Agents</Button>
                </Link>
              }
            />
          </CardContent>
        </Card>
      ) : null}

      {/* Gallery */}
      {!loading && !error && templates.length > 0 ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {templates.map((template) => (
            <Card key={template.id} className="flex flex-col justify-between">
              <CardHeader>
                <div className="flex items-start justify-between gap-2">
                  <CardTitle>{template.name}</CardTitle>
                  {template.category ? (
                    <Badge variant="outline">{template.category}</Badge>
                  ) : null}
                </div>
                <CardDescription>{template.description}</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge variant={riskBadgeVariant(template.risk_level)}>
                    <ShieldAlert className="mr-1 size-3" />
                    {riskLabel(template.risk_level)}
                  </Badge>
                  {(template.required_connections ?? []).map((conn) => (
                    <Badge key={conn} variant="outline">
                      <Plug className="mr-1 size-3" />
                      {conn}
                    </Badge>
                  ))}
                </div>
                <p className="text-xs text-muted-foreground">
                  {template.steps.length} step(s)
                  {(template.placeholders ?? []).length > 0
                    ? ` · ${template.placeholders?.length} placeholder(s) to fill`
                    : ""}
                </p>
              </CardContent>
              <CardFooter className="flex items-center justify-between gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setPlaceholderValues({})
                    setPreviewTemplate(template)
                  }}
                >
                  <Eye className="size-3.5" />
                  Preview steps
                </Button>
                {canBuild ? (
                  <Button
                    size="sm"
                    disabled={usingId === template.id}
                    onClick={() => void handleUseTemplate(template)}
                  >
                    Use template
                  </Button>
                ) : null}
              </CardFooter>
            </Card>
          ))}
        </div>
      ) : null}

      {/* Step preview drawer */}
      <Drawer
        open={Boolean(previewTemplate)}
        onOpenChange={(open) => {
          if (!open) setPreviewTemplate(null)
        }}
      >
        <DrawerContent>
          <DrawerHeader>
            <DrawerTitle>{previewTemplate?.name}</DrawerTitle>
            <DrawerDescription>
              {previewTemplate?.description}
            </DrawerDescription>
            {previewTemplate ? (
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <Badge variant={riskBadgeVariant(previewTemplate.risk_level)}>
                  <ShieldAlert className="mr-1 size-3" />
                  {riskLabel(previewTemplate.risk_level)}
                </Badge>
                {(previewTemplate.required_connections ?? []).length > 0 ? (
                  previewTemplate.required_connections!.map((conn) => (
                    <Badge key={conn} variant="outline">
                      <Plug className="mr-1 size-3" />
                      Requires {conn}
                    </Badge>
                  ))
                ) : (
                  <Badge variant="outline">No external connections</Badge>
                )}
              </div>
            ) : null}
          </DrawerHeader>
          <DrawerBody className="flex flex-col gap-4">
            {(previewTemplate?.placeholders ?? []).length > 0 ? (
              <div className="rounded-lg border border-border bg-surface-subtle/50 p-3">
                <p className="text-xs font-medium text-foreground">
                  Fill in placeholders before creating your draft
                </p>
                <div className="mt-2 flex flex-col gap-2">
                  {previewTemplate!.placeholders!.map((ph) => (
                    <div key={ph.key} className="flex flex-col gap-1">
                      <label className="text-xs text-muted-foreground">
                        {ph.label} (<code>{`{{${ph.key}}}`}</code>)
                      </label>
                      <Input
                        placeholder={`Enter ${ph.label.toLowerCase()}`}
                        value={placeholderValues[ph.key] ?? ""}
                        onChange={(e) =>
                          setPlaceholderValues((prev) => ({
                            ...prev,
                            [ph.key]: e.target.value,
                          }))
                        }
                      />
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
            <ol className="flex flex-col gap-3">
              {(previewTemplate?.steps ?? []).map((step, index) => (
                <li
                  key={step.id ?? `${step.type}-${index}`}
                  className="rounded-lg border border-border bg-surface-subtle/50 p-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium">
                      {index + 1}. {step.title}
                    </span>
                    <Badge variant="outline">{step.type}</Badge>
                  </div>
                  {step.description ? (
                    <p className="mt-1 text-xs text-muted-foreground">
                      {step.description}
                    </p>
                  ) : null}
                  {step.requires_approval ? (
                    <div className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-status-warning">
                      <ShieldCheck className="size-3.5" />
                      Pauses for human approval
                    </div>
                  ) : null}
                </li>
              ))}
            </ol>
          </DrawerBody>
          <DrawerFooter>
            <DrawerClose render={<Button variant="outline" />}>
              Close
            </DrawerClose>
            {previewTemplate ? (
              <Button
                disabled={usingId === previewTemplate.id}
                onClick={() => void handleUseTemplate(previewTemplate)}
              >
                Use template
              </Button>
            ) : null}
          </DrawerFooter>
        </DrawerContent>
      </Drawer>
    </div>
  )
}
