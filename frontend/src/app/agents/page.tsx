import type { Metadata } from "next"
import { AppShell } from "@/components/app-shell"
import { AgentsView } from "@/components/agents-view"

export const metadata: Metadata = {
  title: "Agents — Handoff",
  robots: { index: false, follow: false },
}

export default function AgentsPage() {
  return (
    <AppShell>
      <AgentsView />
    </AppShell>
  )
}
