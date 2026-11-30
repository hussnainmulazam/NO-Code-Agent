import type { Metadata } from "next"
import Link from "next/link"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

export const metadata: Metadata = {
  title: "Terms of Service — Handoff",
  description: "Terms for using the Handoff approval-first AI workflow platform.",
}

export default function TermsPage() {
  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-4xl items-center justify-between px-6 py-4">
          <Link href="/" className="text-lg font-semibold tracking-tight">
            Handoff
          </Link>
          <Link href="/home" className="text-sm text-primary hover:underline">
            Open app
          </Link>
        </div>
      </header>

      <main className="mx-auto flex max-w-4xl flex-col gap-6 px-6 py-12">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h1 className="text-3xl font-semibold tracking-tight">
            Terms of Service
          </h1>
          <Badge variant="outline">Lawyer review required</Badge>
        </div>
        <p className="text-sm text-muted-foreground">
          Draft terms aligned with platform behavior. Sections marked{" "}
          <span className="font-medium text-foreground">[Lawyer review]</span>{" "}
          must be reviewed by legal counsel before public launch.
        </p>

        <Card>
          <CardHeader>
            <CardTitle>1. Human-in-the-loop responsibility [Lawyer review]</CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Handoff provides approval gates, spend caps, and tool allowlists so your team can review external actions before execution. You remain responsible for actions you approve or configure to run without approval.
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>2. Model keys and usage limits</CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            AI calls are routed through your configured provider keys and bounded by workspace spend caps and max steps per run.
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>3. Acceptable use & termination [Lawyer review]</CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            You may not use Handoff for unlawful automation, spam, or unauthorized access to third-party systems. You may stop using the service and delete your account and workspace data at any time in Settings.
          </CardContent>
        </Card>
      </main>
    </div>
  )
}
