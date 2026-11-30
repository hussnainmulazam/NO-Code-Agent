import type { Metadata } from "next"
import Link from "next/link"
import { AppShell } from "@/components/app-shell"
import { DocsShell } from "@/components/docs-shell"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

export const metadata: Metadata = {
  title: "Getting Started — Handoff Docs",
  robots: { index: false, follow: false },
}

export default function DocsGettingStartedPage() {
  return (
    <AppShell>
      <DocsShell>
        <div className="flex flex-col gap-6">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              Getting started: your first agent in 10 minutes
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Build an approval-first workflow without writing code.
            </p>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>1. Connect a tool</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              Open <Link href="/connections" className="text-primary underline">Connections</Link> and link Gmail, Google Sheets, or email sending. Each connector requests only the permissions it needs.
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>2. Pick a template or describe the job</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              Start from <Link href="/templates" className="text-primary underline">Templates</Link> or open the <Link href="/agents/new" className="text-primary underline">Agent builder</Link> and describe what you want done in plain language.
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>3. Test with sample data</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              Use the right-hand Test run panel in the builder to verify each step output before publishing.
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>4. Approve risky steps</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-3 text-sm text-muted-foreground">
              <p>
                When the agent reaches an external send or spend step, it pauses and appears in the Approval Inbox. Review the exact content, edit if needed, and approve or reject.
              </p>
              <div>
                <Link href="/agents/new">
                  <Button size="sm">Create your first agent</Button>
                </Link>
              </div>
            </CardContent>
          </Card>
        </div>
      </DocsShell>
    </AppShell>
  )
}
