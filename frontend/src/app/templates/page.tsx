import type { Metadata } from "next"
import { AppShell } from "@/components/app-shell"
import { TemplatesView } from "@/components/templates-view"

export const metadata: Metadata = {
  title: "Templates — Handoff",
  robots: { index: false, follow: false },
}

export default function TemplatesPage() {
  return (
    <AppShell>
      <TemplatesView />
    </AppShell>
  )
}
