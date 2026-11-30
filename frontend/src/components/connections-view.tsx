"use client"

import * as React from "react"
import Link from "next/link"
import { useSearchParams, useRouter } from "next/navigation"
import { AlertTriangle, CheckCircle2, CircleDashed, Plug, RefreshCw } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { EmptyState } from "@/components/ui/empty-state"
import { Skeleton } from "@/components/ui/skeleton"
import { useToast } from "@/components/ui/toast"
import { useWorkspace } from "@/components/app-shell"
import { apiFetch } from "@/lib/api-client"

export type ConnectionStatus = "connected" | "needs_reconnect" | "disconnected"

export interface ConnectionItem {
  id: string
  provider: "gmail" | "google_sheets" | "http" | "email_send" | string
  name: string
  description?: string
  status: ConnectionStatus
  permissions: string[]
  used_by_agents: { id: string; name: string }[]
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? ""

const statusBadge: Record<
  ConnectionStatus,
  { label: string; classes: string; icon: React.ReactNode }
> = {
  connected: {
    label: "Connected",
    classes:
      "border-status-success-border bg-status-success-bg text-status-success",
    icon: <CheckCircle2 className="size-3.5" aria-hidden="true" />,
  },
  needs_reconnect: {
    label: "Needs reconnect",
    classes:
      "border-status-warning-border bg-status-warning-bg text-status-warning",
    icon: <AlertTriangle className="size-3.5" aria-hidden="true" />,
  },
  disconnected: {
    label: "Not connected",
    classes: "border-border bg-secondary text-secondary-foreground",
    icon: <CircleDashed className="size-3.5" aria-hidden="true" />,
  },
}

export function ConnectionsView() {
  const { toast } = useToast()
  const router = useRouter()
  const searchParams = useSearchParams()
  const { role } = useWorkspace()
  const canManage = role === "owner" || role === "builder"

  const [loading, setLoading] = React.useState(Boolean(API_BASE_URL))
  const [error, setError] = React.useState<string | null>(
    API_BASE_URL ? null : "Backend API URL is not configured."
  )
  const [connections, setConnections] = React.useState<ConnectionItem[]>([])
  const [busyId, setBusyId] = React.useState<string | null>(null)

  // Listen for ?connected=<provider> or ?error=<reason> from OAuth redirects
  React.useEffect(() => {
    const connectedService = searchParams.get("connected")
    const oauthError = searchParams.get("error")

    if (connectedService) {
      toast({
        title: "Connection successful",
        description: `Successfully authorized and connected ${connectedService}.`,
        variant: "success",
      })
      router.replace("/connections")
    } else if (oauthError) {
      toast({
        title: "Connection authorization failed",
        description: oauthError === "access_denied"
          ? "You declined the requested permissions."
          : "Could not complete OAuth authorization. Please check Google OAuth settings.",
        variant: "error",
      })
      router.replace("/connections")
    }
  }, [searchParams, toast, router])

  const fetchConnections = React.useCallback(async () => {
    if (!API_BASE_URL) {
      setError("Backend API URL is not configured.")
      setLoading(false)
      return
    }
    try {
      const res = await apiFetch("/connections")
      if (!res.ok) {
        setError("Could not load connections from the API.")
        return
      }
      const data = (await res.json()) as ConnectionItem[]
      setConnections(Array.isArray(data) ? data : [])
      setError(null)
    } catch {
      setError("Unable to reach the backend API.")
    } finally {
      setLoading(false)
    }
  }, [])

  React.useEffect(() => {
    if (!API_BASE_URL) return
    let active = true
    async function init() {
      await fetchConnections()
      if (!active) return
    }
    void init()
    return () => {
      active = false
    }
  }, [fetchConnections])

  const handleConnect = async (conn: ConnectionItem) => {
    if (!API_BASE_URL) return
    setBusyId(conn.id)
    try {
      const res = await apiFetch(`/connections/${conn.id}/connect`, {
        method: "POST",
      })
      if (!res.ok) {
        toast({
          title: `Could not connect ${conn.name}`,
          description: "Please check your credentials and try again.",
          variant: "error",
        })
        return
      }
      const data = (await res.json().catch(() => null)) as {
        auth_url?: string
      } | null
      if (data?.auth_url) {
        window.location.href = data.auth_url
        return
      }
      toast({
        title: `${conn.name} connected`,
        variant: "success",
      })
      await fetchConnections()
    } catch {
      toast({
        title: "Network error",
        description: "Unable to reach the backend API.",
        variant: "error",
      })
    } finally {
      setBusyId(null)
    }
  }

  const handleDisconnect = async (conn: ConnectionItem) => {
    if (!API_BASE_URL) return
    setBusyId(conn.id)
    try {
      const res = await apiFetch(`/connections/${conn.id}/disconnect`, {
        method: "POST",
      })
      if (!res.ok) {
        toast({
          title: `Could not disconnect ${conn.name}`,
          variant: "error",
        })
        return
      }
      toast({
        title: `${conn.name} disconnected`,
        variant: "default",
      })
      await fetchConnections()
    } catch {
      toast({
        title: "Network error",
        description: "Unable to reach the backend API.",
        variant: "error",
      })
    } finally {
      setBusyId(null)
    }
  }

  const handleTest = async (conn: ConnectionItem) => {
    if (!API_BASE_URL) return
    setBusyId(conn.id)
    try {
      const res = await apiFetch(`/connections/${conn.id}/test`, {
        method: "POST",
      })
      if (!res.ok) {
        toast({
          title: `${conn.name} test failed`,
          description: "Reconnect this integration and try again.",
          variant: "error",
        })
        return
      }
      toast({
        title: `${conn.name} is working`,
        description: "Connection test succeeded.",
        variant: "success",
      })
    } catch {
      toast({
        title: "Network error",
        description: "Unable to reach the backend API.",
        variant: "error",
      })
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Connections</h1>
        <p className="text-sm text-muted-foreground">
          Connect Gmail, Google Sheets, HTTP, and email sending with least-privilege permissions.
        </p>
      </div>

      {/* Loading skeleton */}
      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2">
          <Skeleton className="h-52 w-full" />
          <Skeleton className="h-52 w-full" />
          <Skeleton className="h-52 w-full" />
          <Skeleton className="h-52 w-full" />
        </div>
      ) : null}

      {/* Error state */}
      {!loading && error ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<AlertTriangle className="size-5" />}
              title="Could not load connections"
              description={error}
              action={
                <Button
                  variant="outline"
                  onClick={() => {
                    setLoading(true)
                    setError(null)
                    void fetchConnections()
                  }}
                >
                  Retry
                </Button>
              }
            />
          </CardContent>
        </Card>
      ) : null}

      {/* Empty state */}
      {!loading && !error && connections.length === 0 ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<Plug className="size-5" />}
              title="No connections configured"
              description="Available connectors for this workspace will appear here."
              action={
                <Link href="/agents">
                  <Button variant="outline">Go to Agents</Button>
                </Link>
              }
            />
          </CardContent>
        </Card>
      ) : null}

      {/* Connections grid */}
      {!loading && !error && connections.length > 0 ? (
        <div className="grid gap-4 sm:grid-cols-2">
          {connections.map((conn) => {
            const st = statusBadge[conn.status] ?? statusBadge.disconnected
            return (
              <Card key={conn.id} className="flex flex-col justify-between">
                <CardHeader>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <CardTitle>{conn.name}</CardTitle>
                      {conn.description ? (
                        <CardDescription className="mt-1">
                          {conn.description}
                        </CardDescription>
                      ) : null}
                    </div>
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${st.classes}`}
                    >
                      {st.icon}
                      <span>{st.label}</span>
                    </span>
                  </div>
                </CardHeader>

                <CardContent className="flex flex-col gap-4 text-sm">
                  <div>
                    <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                      Permissions
                    </p>
                    {conn.permissions.length > 0 ? (
                      <ul className="mt-1 list-disc pl-4 text-xs text-foreground">
                        {conn.permissions.map((perm) => (
                          <li key={perm}>{perm}</li>
                        ))}
                      </ul>
                    ) : (
                      <p className="mt-1 text-xs text-muted-foreground">
                        No permissions requested yet.
                      </p>
                    )}
                  </div>

                  <div>
                    <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                      Used by agents
                    </p>
                    {conn.used_by_agents.length > 0 ? (
                      <div className="mt-1.5 flex flex-wrap gap-1.5">
                        {conn.used_by_agents.map((agent) => (
                          <Badge key={agent.id} variant="outline">
                            {agent.name}
                          </Badge>
                        ))}
                      </div>
                    ) : (
                      <p className="mt-1 text-xs text-muted-foreground">
                        Not used by any agent yet.
                      </p>
                    )}
                  </div>
                </CardContent>

                <CardFooter className="flex flex-wrap items-center justify-between gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busyId === conn.id || conn.status === "disconnected"}
                    onClick={() => void handleTest(conn)}
                  >
                    <CheckCircle2 className="size-3.5" />
                    Test connection
                  </Button>

                  {canManage ? (
                    <div className="flex items-center gap-2">
                      {conn.status === "connected" ? (
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={busyId === conn.id}
                          onClick={() => void handleDisconnect(conn)}
                        >
                          Disconnect
                        </Button>
                      ) : (
                        <Button
                          size="sm"
                          disabled={busyId === conn.id}
                          onClick={() => void handleConnect(conn)}
                        >
                          <RefreshCw className="size-3.5" />
                          {conn.status === "needs_reconnect"
                            ? "Reconnect"
                            : "Connect"}
                        </Button>
                      )}
                    </div>
                  ) : null}
                </CardFooter>
              </Card>
            )
          })}
        </div>
      ) : null}
    </div>
  )
}
