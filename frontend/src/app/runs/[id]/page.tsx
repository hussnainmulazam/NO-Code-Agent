import type { Metadata } from "next"
import { Suspense } from "react"
import { AppShell } from "@/components/app-shell"
import { RunDetailView } from "@/components/run-detail-view"
import { Skeleton } from "@/components/ui/skeleton"

export const metadata: Metadata = {
  title: "Run Detail — Handoff",
  robots: { index: false, follow: false },
}

async function RunDetailContent({
  params,
}: {
  params: Promise<{ id: string }>
}) {
  const { id } = await params
  return (
    <AppShell>
      <RunDetailView runId={id} />
    </AppShell>
  )
}

export default function RunDetailPage({
  params,
}: {
  params: Promise<{ id: string }>
}) {
  return (
    <Suspense fallback={<Skeleton className="min-h-screen w-full" />}>
      <RunDetailContent params={params} />
    </Suspense>
  )
}
