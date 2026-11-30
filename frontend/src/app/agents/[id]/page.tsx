import type { Metadata } from "next"
import { Suspense } from "react"
import { AppShell } from "@/components/app-shell"
import { AgentEditorView } from "@/components/agent-editor-view"
import { Skeleton } from "@/components/ui/skeleton"

export const metadata: Metadata = {
  title: "Edit Agent — Handoff",
  robots: { index: false, follow: false },
}

async function AgentEditorContent({
  params,
}: {
  params: Promise<{ id: string }>
}) {
  const { id } = await params
  return (
    <AppShell>
      <AgentEditorView agentId={id} />
    </AppShell>
  )
}

export default function EditAgentPage({
  params,
}: {
  params: Promise<{ id: string }>
}) {
  return (
    <Suspense fallback={<Skeleton className="min-h-screen w-full" />}>
      <AgentEditorContent params={params} />
    </Suspense>
  )
}
