import type { Metadata } from "next"
import { AppShell } from "@/components/app-shell"
import { ConnectionsView } from "@/components/connections-view"

export const metadata: Metadata = {
  title: "Connections — Handoff",
  robots: { index: false, follow: false },
}

export default function ConnectionsPage() {
  return (
    <AppShell>
      <ConnectionsView />
    </AppShell>
  )
}
