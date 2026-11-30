import type { Metadata } from "next"
import { AppShell } from "@/components/app-shell"
import { RunsView } from "@/components/runs-view"

export const metadata: Metadata = {
  title: "Runs — Handoff",
  robots: { index: false, follow: false },
}

export default function RunsPage() {
  return (
    <AppShell>
      <RunsView />
    </AppShell>
  )
}
