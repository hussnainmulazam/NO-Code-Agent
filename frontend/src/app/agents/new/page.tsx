import type { Metadata } from "next"
import dynamic from "next/dynamic"
import { AppShell } from "@/components/app-shell"
import { Skeleton } from "@/components/ui/skeleton"

export const metadata: Metadata = {
  title: "New Agent — Handoff",
  robots: { index: false, follow: false },
}

const AgentBuilder = dynamic(
  () => import("@/components/agent-builder").then((m) => m.AgentBuilder),
  {
    loading: () => (
      <div className="mx-auto flex max-w-2xl flex-col gap-4 py-6">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-56 w-full" />
      </div>
    ),
  }
)

export default function NewAgentPage() {
  return (
    <AppShell>
      <AgentBuilder />
    </AppShell>
  )
}
