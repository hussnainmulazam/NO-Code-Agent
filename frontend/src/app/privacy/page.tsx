import type { Metadata } from "next"
import Link from "next/link"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

export const metadata: Metadata = {
  title: "Privacy Policy — Handoff",
  description:
    "How Handoff reads, stores, protects, and deletes your workspace and connector data.",
}

export default function PrivacyPage() {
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
            Privacy Policy
          </h1>
          <Badge variant="outline">Lawyer review required</Badge>
        </div>
        <p className="text-sm text-muted-foreground">
          This policy describes what Handoff actually reads, stores, and deletes. Sections marked{" "}
          <span className="font-medium text-foreground">[Lawyer review]</span>{" "}
          should be reviewed by legal counsel before public launch.
        </p>

        <Card>
          <CardHeader>
            <CardTitle>1. Data we read</CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Handoff reads only the inputs needed for the agents you build: account email for sign-in, workflow definitions, and data from connectors you explicitly link (such as Gmail messages matching a trigger or Google Sheets rows).
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>2. Data we store</CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            We store workspace records, agent versions, run timelines (step inputs, outputs, token counts, cost, and errors), pending/decided approvals, append-only audit logs, and encrypted OAuth tokens (encrypted at rest; never logged or shown after saving).
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>3. Retention and deletion [Lawyer review]</CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Run logs and audit records are retained according to your workspace retention setting until you delete them or delete your account. You can disconnect any integration at any time in{" "}
            <Link href="/connections" className="text-primary underline">
              Connections
            </Link>{" "}
            or delete your account and workspace data in{" "}
            <Link href="/settings" className="text-primary underline">
              Settings
            </Link>
            .
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>4. Google API Services User Data [Lawyer review]</CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Handoff&apos;s use of information received from Google APIs adheres to the Google API Services User Data Policy, including the Limited Use requirements. Workspace data from Gmail or Sheets is never used to train third-party AI models.
          </CardContent>
        </Card>
      </main>
    </div>
  )
}
