import type { Metadata } from "next"
import { AppShell } from "@/components/app-shell"
import { DocsShell } from "@/components/docs-shell"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

export const metadata: Metadata = {
  title: "How Approvals Work — Handoff Docs",
  robots: { index: false, follow: false },
}

export default function DocsApprovalsPage() {
  return (
    <AppShell>
      <DocsShell>
        <div className="flex flex-col gap-6">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              How approvals work
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              The agent does the work; a human keeps control of every risky action.
            </p>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Default approval rule</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              Any step that sends a message outside your company or spends money defaults to requiring human approval.
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Pause and resume</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              When an approval step is reached, the workflow pauses and saves its exact state in Postgres. An Approver can approve, edit the content then approve, or reject with a reason—even days later—and the run resumes from that exact step.
            </CardContent>
          </Card>
        </div>
      </DocsShell>
    </AppShell>
  )
}
