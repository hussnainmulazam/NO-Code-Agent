"use client"

import * as React from "react"
import Link from "next/link"
import { ArrowRight, CheckCircle2, Circle } from "lucide-react"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"

interface ChecklistStep {
  id: string
  title: string
  description: string
  href: string
  cta: string
}

const checklistSteps: ChecklistStep[] = [
  {
    id: "connect",
    title: "1. Connect a tool",
    description: "Link Gmail, Google Sheets, HTTP, or email sending.",
    href: "/connections",
    cta: "Open Connections",
  },
  {
    id: "template",
    title: "2. Pick a template",
    description: "Copy Hiring screener, Invoice checker, or Support triage.",
    href: "/templates",
    cta: "Browse Templates",
  },
  {
    id: "test",
    title: "3. Run a test",
    description: "Try your workflow with sample data in the builder.",
    href: "/agents/new",
    cta: "Open Builder",
  },
  {
    id: "approve",
    title: "4. Approve once",
    description: "Review and approve a paused step in the Approval Inbox.",
    href: "/approvals",
    cta: "Approval Inbox",
  },
]

export function OnboardingChecklist() {
  const [completedIds, setCompletedIds] = React.useState<string[]>([])

  React.useEffect(() => {
    const raw = window.localStorage.getItem("handoff-onboarding-completed")
    if (raw) {
      try {
        const parsed = JSON.parse(raw) as string[]
        if (Array.isArray(parsed)) {
          queueMicrotask(() => setCompletedIds(parsed))
        }
      } catch {
        // ignore invalid localStorage
      }
    }
  }, [])

  const toggleStep = (id: string) => {
    setCompletedIds((prev) => {
      const next = prev.includes(id)
        ? prev.filter((item) => item !== id)
        : [...prev, id]
      window.localStorage.setItem(
        "handoff-onboarding-completed",
        JSON.stringify(next)
      )
      return next
    })
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>First-run checklist</CardTitle>
        <CardDescription>
          Complete these four steps to launch your first approval-first agent ({completedIds.length} of {checklistSteps.length} done).
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3 sm:grid-cols-2">
        {checklistSteps.map((step) => {
          const done = completedIds.includes(step.id)
          return (
            <div
              key={step.id}
              className="flex items-start justify-between gap-3 rounded-lg border border-border bg-surface-subtle/50 p-3"
            >
              <div className="flex items-start gap-2.5">
                <button
                  type="button"
                  onClick={() => toggleStep(step.id)}
                  aria-label={`Mark ${step.title} as ${done ? "incomplete" : "complete"}`}
                  className="mt-0.5 text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {done ? (
                    <CheckCircle2 className="size-4 text-status-success" />
                  ) : (
                    <Circle className="size-4 text-muted-foreground" />
                  )}
                </button>
                <div>
                  <p
                    className={`text-sm font-medium ${
                      done ? "line-through text-muted-foreground" : ""
                    }`}
                  >
                    {step.title}
                  </p>
                  <p className="mt-0.5 text-xs text-muted-foreground">
                    {step.description}
                  </p>
                </div>
              </div>
              <Link
                href={step.href}
                className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-primary hover:underline"
              >
                {step.cta}
                <ArrowRight className="size-3" />
              </Link>
            </div>
          )
        })}
      </CardContent>
    </Card>
  )
}
