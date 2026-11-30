import type { Metadata } from "next"
import { AppShell } from "@/components/app-shell"
import { DocsShell } from "@/components/docs-shell"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

export const metadata: Metadata = {
  title: "Troubleshooting — Handoff Docs",
  robots: { index: false, follow: false },
}

export default function DocsTroubleshootingPage() {
  return (
    <AppShell>
      <DocsShell>
        <div className="flex flex-col gap-6">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              Troubleshooting
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Common issues and how to resolve them cleanly.
            </p>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>A model timed out or returned a rate limit (429)</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              The model router automatically tries the next model in your fallback chain. If every model fails, the run pauses cleanly—open the Run detail page and click Retry failed step.
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>A connection shows &quot;Needs reconnect&quot;</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              OAuth tokens can expire or be revoked. Open Connections and click Reconnect on that integration, then use Test connection to verify it works.
            </CardContent>
          </Card>
        </div>
      </DocsShell>
    </AppShell>
  )
}
