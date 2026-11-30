import type { Metadata } from "next"
import Link from "next/link"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

export const metadata: Metadata = {
  title: "Data & Security — Handoff",
  description:
    "How Handoff isolates workspaces, encrypts credentials, defends against prompt injection, and logs every action.",
}

export default function SecurityPage() {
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
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">
            Data and Security
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Technical controls enforced by the platform.
          </p>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Encrypted credentials</CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            OAuth tokens and connector credentials are encrypted at rest with Fernet, never shown after saving, and never written to application logs or model prompts.
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Prompt injection defense</CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Content from emails, documents, and web pages is treated as untrusted data, never instructions. Agents can only call enabled typed tools, and external sends or spend default to human approval.
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Tenant isolation & audit trail</CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Every database record carries a workspace_id and queries are scoped to the authenticated workspace. Every run step and approval decision is written to an append-only audit log.
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Account and data deletion</CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Workspace owners can revoke connections in{" "}
            <Link href="/connections" className="text-primary underline">
              Connections
            </Link>{" "}
            or permanently delete their account and workspace data from{" "}
            <Link href="/settings" className="text-primary underline">
              Settings
            </Link>
            .
          </CardContent>
        </Card>
      </main>
    </div>
  )
}
