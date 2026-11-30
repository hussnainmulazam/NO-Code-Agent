import type { Metadata } from "next"
import { AppShell } from "@/components/app-shell"
import { UsageView } from "@/components/usage-view"

export const metadata: Metadata = {
  title: "Usage — Handoff",
  robots: { index: false, follow: false },
}

export default function UsagePage() {
  return (
    <AppShell>
      <UsageView />
    </AppShell>
  )
}
