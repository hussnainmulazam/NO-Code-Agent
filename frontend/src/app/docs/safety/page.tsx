import type { Metadata } from "next"
import { AppShell } from "@/components/app-shell"
import { DocsShell } from "@/components/docs-shell"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

export const metadata: Metadata = {
  title: "Safety and Limits — Handoff Docs",
  robots: { index: false, follow: false },
}

export default function DocsSafetyPage() {
  return (
    <AppShell>
      <DocsShell>
        <div className="flex flex-col gap-6">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              Safety and limits
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Guardrails that keep automated workflows predictable and bounded.
            </p>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Prompt injection defense</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              Text from emails, documents, and web pages is treated strictly as untrusted data. An agent can only call tools enabled for it, with validated inputs, and side effects wait for human approval.
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Spend caps, step limits, and global pause</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              Configure monthly spend caps and max steps per run on the Usage page. Use Global pause to immediately stop all new runs in your workspace.
            </CardContent>
          </Card>
        </div>
      </DocsShell>
    </AppShell>
  )
}
