import type { Metadata } from "next"
import { AppShell } from "@/components/app-shell"
import { DocsShell } from "@/components/docs-shell"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

export const metadata: Metadata = {
  title: "Connections Guide — Handoff Docs",
  robots: { index: false, follow: false },
}

export default function DocsConnectionsPage() {
  return (
    <AppShell>
      <DocsShell>
        <div className="flex flex-col gap-6">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              Connections guide
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Tools are the only way an agent can act outside the platform.
            </p>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Gmail & Email send</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              Connect Gmail via OAuth to watch for new incoming emails (such as CVs or invoices) and send approved replies. Credentials are encrypted at rest and never shown in logs.
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Google Sheets</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              Read rows or append structured records after an approval step completes.
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>HTTP requests</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              Call external APIs using a strict domain allowlist configured for your workspace.
            </CardContent>
          </Card>
        </div>
      </DocsShell>
    </AppShell>
  )
}
