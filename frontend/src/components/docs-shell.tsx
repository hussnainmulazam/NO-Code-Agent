"use client"

import * as React from "react"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { cn } from "cn"
import { stepDocs } from "@/lib/docs-content"

const guideLinks = [
  { label: "Getting started", href: "/docs" },
  { label: "Connections guide", href: "/docs/connections" },
  { label: "How approvals work", href: "/docs/approvals" },
  { label: "Safety and limits", href: "/docs/safety" },
  { label: "Troubleshooting", href: "/docs/troubleshooting" },
]

export function DocsShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()

  return (
    <div className="mx-auto grid max-w-6xl gap-8 md:grid-cols-12">
      <aside className="md:col-span-3">
        <nav aria-label="Documentation navigation" className="flex flex-col gap-6">
          <div>
            <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Guides
            </p>
            <ul className="flex flex-col gap-1">
              {guideLinks.map((item) => {
                const active = pathname === item.href
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      className={cn(
                        "block rounded-md px-3 py-1.5 text-sm transition-colors",
                        active
                          ? "bg-accent font-medium text-accent-foreground"
                          : "text-muted-foreground hover:bg-muted hover:text-foreground"
                      )}
                    >
                      {item.label}
                    </Link>
                  </li>
                )
              })}
            </ul>
          </div>

          <div>
            <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Step types
            </p>
            <ul className="flex flex-col gap-1">
              {stepDocs.map((step) => {
                const href = `/docs/steps/${step.slug}`
                const active = pathname === href
                return (
                  <li key={step.slug}>
                    <Link
                      href={href}
                      className={cn(
                        "block rounded-md px-3 py-1.5 text-sm transition-colors",
                        active
                          ? "bg-accent font-medium text-accent-foreground"
                          : "text-muted-foreground hover:bg-muted hover:text-foreground"
                      )}
                    >
                      {step.title}
                    </Link>
                  </li>
                )
              })}
            </ul>
          </div>
        </nav>
      </aside>

      <div className="min-w-0 md:col-span-9">{children}</div>
    </div>
  )
}
