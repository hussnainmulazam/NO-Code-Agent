import type { Metadata } from "next"
import { AppShell } from "@/components/app-shell"
import { ApprovalInbox } from "@/components/approval-inbox"

export const metadata: Metadata = {
  title: "Approval Inbox — Handoff",
  robots: { index: false, follow: false },
}

export default function ApprovalsPage() {
  return (
    <AppShell>
      <ApprovalInbox />
    </AppShell>
  )
}
