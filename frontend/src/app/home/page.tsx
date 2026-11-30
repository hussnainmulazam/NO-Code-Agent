import type { Metadata } from "next"
import { AppShell } from "@/components/app-shell"
import { HomeActionCenter } from "@/components/home-action-center"

export const metadata: Metadata = {
  title: "Home — Handoff",
  robots: { index: false, follow: false },
}

export default function HomePage() {
  return (
    <AppShell>
      <HomeActionCenter />
    </AppShell>
  )
}
