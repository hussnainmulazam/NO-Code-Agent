import type { Metadata } from "next"
import { Suspense } from "react"
import Link from "next/link"
import { notFound } from "next/navigation"
import { AppShell } from "@/components/app-shell"
import { DocsShell } from "@/components/docs-shell"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { getStepDoc, stepDocs } from "@/lib/docs-content"

export const metadata: Metadata = {
  title: "Step Reference — Handoff Docs",
  robots: { index: false, follow: false },
}

export function generateStaticParams() {
  return stepDocs.map((step) => ({ type: step.slug }))
}

async function StepDocContent({
  params,
}: {
  params: Promise<{ type: string }>
}) {
  const { type } = await params
  const doc = getStepDoc(type)
  if (!doc) {
    notFound()
  }

  return (
    <AppShell>
      <DocsShell>
        <div className="flex flex-col gap-6">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              Step: {doc.title}
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">{doc.summary}</p>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>When to use it</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              {doc.whenToUse}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Settings</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="list-disc pl-5 text-sm text-muted-foreground">
                {doc.settings.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Safety behavior</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              {doc.safetyNote}
            </CardContent>
          </Card>

          <div>
            <Link
              href="/agents/new"
              className="text-sm font-medium text-primary hover:underline"
            >
              Open Agent builder
            </Link>
          </div>
        </div>
      </DocsShell>
    </AppShell>
  )
}

export default function StepDocPage({
  params,
}: {
  params: Promise<{ type: string }>
}) {
  return (
    <Suspense fallback={<Skeleton className="min-h-screen w-full" />}>
      <StepDocContent params={params} />
    </Suspense>
  )
}
