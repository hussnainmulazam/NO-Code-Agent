import type { Metadata } from "next"
import Link from "next/link"
import { ArrowRight, CheckCircle2, Lock, ShieldCheck, Workflow } from "lucide-react"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"

export const metadata: Metadata = {
  title: "Handoff — Approval-first AI agents for operations teams",
  description:
    "Describe a workflow in plain language. Handoff builds an AI agent that uses your tools, pauses for human approval on risky steps, and logs every action.",
  openGraph: {
    title: "Handoff — Approval-first AI agents for operations teams",
    description:
      "The agent does the work, the human keeps control. Built for HR, finance ops, support, and procurement.",
    type: "website",
  },
}

const steps = [
  {
    number: "1",
    title: "Describe the job",
    description:
      "Write what you want done in plain language or start from a ready template. Edit every step in a clear list.",
  },
  {
    number: "2",
    title: "Connect your tools",
    description:
      "Link Gmail, Google Sheets, HTTP webhooks, or email sending with least-privilege permissions.",
  },
  {
    number: "3",
    title: "Approve before it acts",
    description:
      "The agent pauses before sending emails or spending money. Review the exact draft, edit if needed, and approve or reject.",
  },
]

const templates = [
  {
    name: "Hiring screener",
    description:
      "Reads incoming CV emails, scores candidates against your job description, asks HR to approve, and sends the next-stage email.",
  },
  {
    name: "Invoice checker",
    description:
      "Reads invoice emails, extracts vendor and total fields, flags mismatches for finance approval, and logs approved rows to Sheets.",
  },
  {
    name: "Support triage",
    description:
      "Reads incoming tickets, classifies urgency, drafts replies for human review, and escalates complex cases.",
  },
]

const faqs = [
  {
    q: "Can an agent send an email or spend money on its own?",
    a: "No. Any step that sends something outside your company or spends money defaults to requiring human approval before it runs.",
  },
  {
    q: "Do I need to write code?",
    a: "No. You describe the workflow in plain language, review the proposed steps, and test it with sample data before publishing.",
  },
  {
    q: "What happens if an AI model fails or hits a rate limit?",
    a: "Handoff tries your configured fallback models. If all models fail, the run pauses cleanly with a Retry button instead of crashing.",
  },
]

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <Link href="/" className="text-lg font-semibold tracking-tight">
            Handoff
          </Link>
          <nav aria-label="Landing navigation" className="flex items-center gap-3">
            <Link
              href="#how-it-works"
              className="hidden text-sm text-muted-foreground hover:text-foreground sm:inline"
            >
              How it works
            </Link>
            <Link
              href="#security"
              className="hidden text-sm text-muted-foreground hover:text-foreground sm:inline"
            >
              Security
            </Link>
            <Link href="/home">
              <Button size="sm">Open app</Button>
            </Link>
          </nav>
        </div>
      </header>

      <main>
        {/* Hero */}
        <section className="mx-auto max-w-4xl px-6 py-20 text-center">
          <h1 className="text-3xl font-semibold tracking-tight sm:text-5xl">
            The agent does the work. You keep control.
          </h1>
          <p className="mx-auto mt-4 max-w-2xl text-base text-muted-foreground sm:text-lg">
            Describe a workflow in plain language. Handoff builds an AI agent that uses your connected tools, pauses for human approval on risky steps, and logs every action.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Link href="/home">
              <Button size="lg">
                Start building
                <ArrowRight className="size-4" />
              </Button>
            </Link>
            <Link href="/templates">
              <Button size="lg" variant="outline">
                View templates
              </Button>
            </Link>
          </div>
        </section>

        {/* How it works in 3 steps */}
        <section
          id="how-it-works"
          className="border-t border-border bg-surface py-16"
        >
          <div className="mx-auto max-w-6xl px-6">
            <h2 className="text-2xl font-semibold tracking-tight">
              How it works in 3 steps
            </h2>
            <div className="mt-8 grid gap-6 md:grid-cols-3">
              {steps.map((step) => (
                <Card key={step.number}>
                  <CardHeader>
                    <CardDescription className="font-mono text-xs">
                      Step {step.number}
                    </CardDescription>
                    <CardTitle>{step.title}</CardTitle>
                  </CardHeader>
                  <CardContent className="text-sm text-muted-foreground">
                    {step.description}
                  </CardContent>
                </Card>
              ))}
            </div>
          </div>
        </section>

        {/* Approval-first section */}
        <section className="mx-auto max-w-6xl px-6 py-16">
          <div className="grid gap-8 md:grid-cols-2 md:items-center">
            <div>
              <div className="inline-flex items-center gap-2 rounded-full border border-status-warning-border bg-status-warning-bg px-3 py-1 text-xs font-medium text-status-warning">
                <ShieldCheck className="size-3.5" />
                Approval-first by default
              </div>
              <h2 className="mt-4 text-2xl font-semibold tracking-tight">
                Review the exact action before it leaves your team
              </h2>
              <p className="mt-3 text-sm text-muted-foreground">
                When an agent reaches a step that sends an email, calls an external webhook, or updates a record, it pauses and saves its exact state. Approvers see what it wants to do, why, and the full draft content—and can approve, edit, or reject days later.
              </p>
            </div>
            <Card>
              <CardHeader>
                <CardTitle>What every approval shows</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-col gap-3 text-sm">
                <div className="flex items-start gap-2.5">
                  <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-status-success" />
                  <span>Plain-language summary of what the agent wants to do and why</span>
                </div>
                <div className="flex items-start gap-2.5">
                  <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-status-success" />
                  <span>The exact email body, recipient, or payload with inline editing</span>
                </div>
                <div className="flex items-start gap-2.5">
                  <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-status-success" />
                  <span>Full decision history and append-only audit log</span>
                </div>
              </CardContent>
            </Card>
          </div>
        </section>

        {/* Templates */}
        <section className="border-t border-border bg-surface py-16">
          <div className="mx-auto max-w-6xl px-6">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h2 className="text-2xl font-semibold tracking-tight">
                  Starter templates
                </h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  Copy a ready workflow and adjust its steps for your team.
                </p>
              </div>
              <Link href="/templates">
                <Button variant="outline">Explore templates</Button>
              </Link>
            </div>
            <div className="mt-8 grid gap-6 md:grid-cols-3">
              {templates.map((tpl) => (
                <Card key={tpl.name}>
                  <CardHeader>
                    <Workflow className="mb-2 size-5 text-primary" />
                    <CardTitle>{tpl.name}</CardTitle>
                  </CardHeader>
                  <CardContent className="text-sm text-muted-foreground">
                    {tpl.description}
                  </CardContent>
                </Card>
              ))}
            </div>
          </div>
        </section>

        {/* Security */}
        <section id="security" className="mx-auto max-w-6xl px-6 py-16">
          <div className="flex items-center gap-2 text-primary">
            <Lock className="size-4" />
            <span className="text-xs font-medium uppercase tracking-wide">
              Security & guardrails
            </span>
          </div>
          <h2 className="mt-2 text-2xl font-semibold tracking-tight">
            Built to be trusted with real operations
          </h2>
          <div className="mt-6 grid gap-6 sm:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Prompt injection defense</CardTitle>
              </CardHeader>
              <CardContent className="text-sm text-muted-foreground">
                Content from emails and web pages is treated as untrusted data, never instructions. Agents can only call enabled typed tools, and external actions wait for approval.
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Spend caps & global pause</CardTitle>
              </CardHeader>
              <CardContent className="text-sm text-muted-foreground">
                Set monthly spend caps, step limits, and domain allowlists. Pause all workspace runs immediately with one switch.
              </CardContent>
            </Card>
          </div>
        </section>

        {/* FAQ */}
        <section className="border-t border-border bg-surface py-16">
          <div className="mx-auto max-w-4xl px-6">
            <h2 className="text-2xl font-semibold tracking-tight">
              Frequently asked questions
            </h2>
            <div className="mt-6 flex flex-col gap-4">
              {faqs.map((item) => (
                <Card key={item.q}>
                  <CardHeader>
                    <CardTitle className="text-base">{item.q}</CardTitle>
                  </CardHeader>
                  <CardContent className="text-sm text-muted-foreground">
                    {item.a}
                  </CardContent>
                </Card>
              ))}
            </div>
          </div>
        </section>

        {/* CTA */}
        <section className="mx-auto max-w-4xl px-6 py-20 text-center">
          <h2 className="text-2xl font-semibold tracking-tight">
            Ready to build your first approval-first agent?
          </h2>
          <p className="mt-2 text-sm text-muted-foreground">
            Connect a tool, test with sample data, and keep a human in the loop.
          </p>
          <div className="mt-6">
            <Link href="/home">
              <Button size="lg">
                Get started
                <ArrowRight className="size-4" />
              </Button>
            </Link>
          </div>
        </section>
      </main>

      <footer className="border-t border-border bg-surface py-8">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 text-sm text-muted-foreground">
          <span>Handoff — AI agents that work, with you in control.</span>
          <nav aria-label="Legal and security" className="flex items-center gap-4">
            <Link href="/privacy" className="hover:text-foreground">
              Privacy Policy
            </Link>
            <Link href="/terms" className="hover:text-foreground">
              Terms
            </Link>
            <Link href="/security" className="hover:text-foreground">
              Data &amp; Security
            </Link>
          </nav>
        </div>
      </footer>
    </div>
  )
}
