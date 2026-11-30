"use client"

import * as React from "react"
import { useRouter } from "next/navigation"
import { AlertTriangle, Key, Plus, Trash2, Users } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { EmptyState } from "@/components/ui/empty-state"
import { Input } from "@/components/ui/input"
import {
  Modal,
  ModalClose,
  ModalContent,
  ModalDescription,
  ModalFooter,
  ModalHeader,
  ModalTitle,
} from "@/components/ui/modal"
import { Select } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useToast } from "@/components/ui/toast"
import { useWorkspace } from "@/components/app-shell"
import { apiFetch } from "@/lib/api-client"

interface MemberItem {
  id: string
  email: string
  name?: string | null
  role: "owner" | "approver"
}

interface ApiKeyItem {
  id: string
  name: string
  prefix: string
  created_at: string
}

interface AuditLogItem {
  id: string
  actor: string
  action: string
  target: string
  created_at: string
}

interface SettingsPayload {
  workspace: {
    id: string
    name: string
  }
  members: MemberItem[]
  api_keys: ApiKeyItem[]
  audit_logs: AuditLogItem[]
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? ""

export function SettingsView() {
  const router = useRouter()
  const { toast } = useToast()
  const { role } = useWorkspace()
  const isOwner = role === "owner"

  const [loading, setLoading] = React.useState(Boolean(API_BASE_URL))
  const [error, setError] = React.useState<string | null>(
    API_BASE_URL ? null : "Backend API URL is not configured."
  )
  const [data, setData] = React.useState<SettingsPayload | null>(null)
  const [workspaceName, setWorkspaceName] = React.useState("")
  const [busy, setBusy] = React.useState(false)

  const [inviteEmail, setInviteEmail] = React.useState("")
  const [inviteRole, setInviteRole] = React.useState<"owner" | "approver">("approver")

  const [newKeyOpen, setNewKeyOpen] = React.useState(false)
  const [newKeyName, setNewKeyName] = React.useState("")
  const [createdKeySecret, setCreatedKeySecret] = React.useState<string | null>(null)

  const [auditSearch, setAuditSearch] = React.useState("")
  const [auditActionFilter, setAuditActionFilter] = React.useState("all")
  const [deleteAccountOpen, setDeleteAccountOpen] = React.useState(false)
  const [deleteConfirmText, setDeleteConfirmText] = React.useState("")
  const [notifPrefs, setNotifPrefs] = React.useState({
    in_app_approvals: true,
    email_approvals: true,
    daily_digest: true,
    run_failed_alerts: true,
    spend_cap_alerts: true,
  })

  const fetchSettings = React.useCallback(async () => {
    if (!API_BASE_URL) {
      setError("Backend API URL is not configured.")
      setLoading(false)
      return
    }
    try {
      const [res, prefsRes] = await Promise.all([
        apiFetch("/settings"),
        apiFetch("/notifications/preferences"),
      ])
      if (!res.ok) {
        setError("Could not load workspace settings from the API.")
        return
      }
      const payload = (await res.json()) as SettingsPayload
      setData(payload)
      setWorkspaceName(payload.workspace?.name ?? "")
      if (prefsRes.ok) {
        const prefsPayload = (await prefsRes.json()) as typeof notifPrefs
        setNotifPrefs(prefsPayload)
      }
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
      await fetchSettings()
      if (!active) return
    }
    void init()
    return () => {
      active = false
    }
  }, [fetchSettings])

  const handleSaveProfile = async () => {
    if (!API_BASE_URL || !workspaceName.trim()) return
    setBusy(true)
    try {
      const res = await apiFetch("/workspace", {
        method: "PUT",
        body: JSON.stringify({ name: workspaceName.trim() }),
      })
      if (!res.ok) {
        toast({ title: "Could not save workspace name", variant: "error" })
        return
      }
      toast({ title: "Workspace updated", variant: "success" })
      await fetchSettings()
    } catch {
      toast({ title: "Network error", variant: "error" })
    } finally {
      setBusy(false)
    }
  }

  const handleInviteMember = async () => {
    if (!API_BASE_URL || !inviteEmail.trim()) return
    setBusy(true)
    try {
      const res = await apiFetch("/memberships", {
        method: "POST",
        body: JSON.stringify({
          email: inviteEmail.trim(),
          role: inviteRole,
        }),
      })
      if (!res.ok) {
        toast({ title: "Could not invite member", variant: "error" })
        return
      }
      toast({ title: "Member added", variant: "success" })
      setInviteEmail("")
      await fetchSettings()
    } catch {
      toast({ title: "Network error", variant: "error" })
    } finally {
      setBusy(false)
    }
  }

  const handleRoleChange = async (memberId: string, role: "owner" | "approver") => {
    if (!API_BASE_URL) return
    setBusy(true)
    try {
      const res = await apiFetch(`/memberships/${memberId}`, {
        method: "PUT",
        body: JSON.stringify({ role }),
      })
      if (!res.ok) {
        toast({ title: "Could not update role", variant: "error" })
        return
      }
      toast({ title: "Role updated", variant: "success" })
      await fetchSettings()
    } catch {
      toast({ title: "Network error", variant: "error" })
    } finally {
      setBusy(false)
    }
  }

  const handleCreateApiKey = async () => {
    if (!API_BASE_URL || !newKeyName.trim()) return
    setBusy(true)
    try {
      const res = await apiFetch("/api-keys", {
        method: "POST",
        body: JSON.stringify({ name: newKeyName.trim() }),
      })
      if (!res.ok) {
        toast({ title: "Could not create API key", variant: "error" })
        return
      }
      const created = (await res.json()) as { secret?: string }
      setCreatedKeySecret(created.secret ?? null)
      setNewKeyName("")
      await fetchSettings()
    } catch {
      toast({ title: "Network error", variant: "error" })
    } finally {
      setBusy(false)
    }
  }

  const handleRevokeKey = async (keyId: string) => {
    if (!API_BASE_URL) return
    setBusy(true)
    try {
      const res = await apiFetch(`/api-keys/${keyId}`, {
        method: "DELETE",
      })
      if (!res.ok) {
        toast({ title: "Could not revoke API key", variant: "error" })
        return
      }
      toast({ title: "API key revoked", variant: "default" })
      await fetchSettings()
    } catch {
      toast({ title: "Network error", variant: "error" })
    } finally {
      setBusy(false)
    }
  }

  const handleDeleteAccount = async () => {
    if (!API_BASE_URL || deleteConfirmText !== "DELETE") return
    setBusy(true)
    try {
      const res = await apiFetch("/account", {
        method: "DELETE",
      })
      if (!res.ok) {
        toast({
          title: "Could not delete account",
          description: "Please try again or contact support.",
          variant: "error",
        })
        return
      }
      toast({
        title: "Account and workspace data deleted",
        variant: "success",
      })
      setDeleteAccountOpen(false)
      router.push("/")
    } catch {
      toast({ title: "Network error", variant: "error" })
    } finally {
      setBusy(false)
    }
  }

  const auditActions = Array.from(
    new Set((data?.audit_logs ?? []).map((l) => l.action))
  ).sort()

  const filteredAudit = (data?.audit_logs ?? []).filter((entry) => {
    const q = auditSearch.trim().toLowerCase()
    const matchesSearch =
      !q ||
      entry.actor.toLowerCase().includes(q) ||
      entry.target.toLowerCase().includes(q) ||
      entry.action.toLowerCase().includes(q)
    const matchesAction =
      auditActionFilter === "all" || entry.action === auditActionFilter
    return matchesSearch && matchesAction
  })

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="text-sm text-muted-foreground">
          Manage your workspace profile, team roles, API keys, and audit log.
        </p>
      </div>

      {/* Loading skeleton */}
      {loading ? (
        <div className="flex flex-col gap-4">
          <Skeleton className="h-10 w-80" />
          <Skeleton className="h-56 w-full" />
        </div>
      ) : null}

      {/* Error state */}
      {!loading && error ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<AlertTriangle className="size-5" />}
              title="Could not load settings"
              description={error}
              action={
                <Button
                  variant="outline"
                  onClick={() => {
                    setLoading(true)
                    setError(null)
                    void fetchSettings()
                  }}
                >
                  Retry
                </Button>
              }
            />
          </CardContent>
        </Card>
      ) : null}

      {/* Tabs */}
      {!loading && !error && data ? (
        <Tabs defaultValue="profile">
          <TabsList>
            <TabsTrigger value="profile">Workspace</TabsTrigger>
            <TabsTrigger value="notifications">Notifications</TabsTrigger>
            <TabsTrigger value="team">Team & roles</TabsTrigger>
            <TabsTrigger value="keys">API keys</TabsTrigger>
            <TabsTrigger value="audit">Audit log</TabsTrigger>
          </TabsList>

          {/* Workspace profile */}
          <TabsContent value="profile" className="flex flex-col gap-6">
            <Card>
              <CardHeader>
                <CardTitle>Workspace profile</CardTitle>
                <CardDescription>
                  Update the display name for this workspace.
                </CardDescription>
              </CardHeader>
              <CardContent className="flex max-w-md flex-col gap-4">
                <div className="flex flex-col gap-1.5">
                  <label htmlFor="ws-name" className="text-sm font-medium">
                    Workspace name
                  </label>
                  <Input
                    id="ws-name"
                    value={workspaceName}
                    onChange={(e) => setWorkspaceName(e.target.value)}
                  />
                </div>
                {isOwner ? (
                  <div>
                    <Button
                      disabled={busy || !workspaceName.trim()}
                      onClick={() => void handleSaveProfile()}
                    >
                      Save changes
                    </Button>
                  </div>
                ) : null}
              </CardContent>
            </Card>

            <Card className="border-status-danger-border">
              <CardHeader>
                <CardTitle className="text-status-danger">
                  Delete account and data
                </CardTitle>
                <CardDescription>
                  Permanently remove your account, workspace agents, run logs, approvals, and encrypted connector tokens.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <Button
                  variant="destructive"
                  onClick={() => {
                    setDeleteConfirmText("")
                    setDeleteAccountOpen(true)
                  }}
                >
                  Delete account and data
                </Button>
              </CardContent>
            </Card>
          </TabsContent>

          {/* Team members and roles */}
          <TabsContent value="team">
            <Card>
              <CardHeader>
                <CardTitle>Team members and roles</CardTitle>
                <CardDescription>
                  Owners manage workspace settings and agents; Approvers review and decide approvals.
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                {isOwner ? (
                  <div className="flex flex-wrap items-center gap-2">
                  <div className="w-full sm:max-w-xs">
                    <Input
                      type="email"
                      placeholder="colleague@company.com"
                      value={inviteEmail}
                      onChange={(e) => setInviteEmail(e.target.value)}
                      aria-label="Member email"
                    />
                  </div>
                  <div className="w-36">
                    <Select
                      aria-label="Member role"
                      value={inviteRole}
                      onChange={(e) =>
                        setInviteRole(e.target.value as "owner" | "approver")
                      }
                      options={[
                        { value: "approver", label: "Approver" },
                        { value: "owner", label: "Owner" },
                      ]}
                    />
                  </div>
                  <Button
                    disabled={busy || !inviteEmail.trim()}
                    onClick={() => void handleInviteMember()}
                  >
                    <Plus className="size-4" />
                    Add member
                  </Button>
                </div>
                ) : null}

                {data.members.length === 0 ? (
                  <EmptyState
                    icon={<Users className="size-5" />}
                    title="No team members yet"
                    description="Add an Owner or Approver above."
                  />
                ) : (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Member</TableHead>
                        <TableHead>Role</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {data.members.map((member) => (
                        <TableRow key={member.id}>
                          <TableCell>
                            <p className="font-medium">
                              {member.name || member.email}
                            </p>
                            <p className="text-xs text-muted-foreground">
                              {member.email}
                            </p>
                          </TableCell>
                          <TableCell className="w-44">
                            <Select
                              aria-label={`Role for ${member.email}`}
                              value={member.role}
                              disabled={busy}
                              onChange={(e) =>
                                void handleRoleChange(
                                  member.id,
                                  e.target.value as "owner" | "approver"
                                )
                              }
                              options={[
                                { value: "owner", label: "Owner" },
                                { value: "approver", label: "Approver" },
                              ]}
                            />
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          {/* API keys */}
          <TabsContent value="keys">
            <Card>
              <CardHeader className="flex flex-row items-center justify-between gap-2">
                <div>
                  <CardTitle>API keys</CardTitle>
                  <CardDescription>
                    Keys are shown once at creation and stored hashed.
                  </CardDescription>
                </div>
                {isOwner ? (
                  <Button
                    size="sm"
                    onClick={() => {
                      setCreatedKeySecret(null)
                      setNewKeyOpen(true)
                    }}
                  >
                    <Plus className="size-4" />
                    Create key
                  </Button>
                ) : null}
              </CardHeader>
              <CardContent>
                {data.api_keys.length === 0 ? (
                  <EmptyState
                    icon={<Key className="size-5" />}
                    title="No API keys"
                    description="Create a workspace API key to trigger agents from external systems."
                  />
                ) : (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Name</TableHead>
                        <TableHead>Prefix</TableHead>
                        <TableHead>Created</TableHead>
                        <TableHead className="text-right">Revoke</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {data.api_keys.map((key) => (
                        <TableRow key={key.id}>
                          <TableCell className="font-medium">{key.name}</TableCell>
                          <TableCell className="font-mono text-xs text-muted-foreground">
                            {key.prefix}...
                          </TableCell>
                          <TableCell className="text-muted-foreground">
                            {new Date(key.created_at).toLocaleDateString()}
                          </TableCell>
                          <TableCell className="text-right">
                            <Button
                              size="icon-sm"
                              variant="ghost"
                              disabled={busy}
                              onClick={() => void handleRevokeKey(key.id)}
                              aria-label={`Revoke ${key.name}`}
                            >
                              <Trash2 className="size-3.5 text-destructive" />
                            </Button>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          {/* Audit log */}
          <TabsContent value="audit">
            <Card>
              <CardHeader>
                <CardTitle>Audit log</CardTitle>
                <CardDescription>
                  Append-only record of workspace actions and approval decisions.
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                <div className="flex flex-wrap items-center gap-3">
                  <div className="w-full sm:max-w-xs">
                    <Input
                      placeholder="Search actor, action, or target..."
                      value={auditSearch}
                      onChange={(e) => setAuditSearch(e.target.value)}
                      aria-label="Search audit log"
                    />
                  </div>
                  <div className="w-48">
                    <Select
                      aria-label="Filter by action"
                      value={auditActionFilter}
                      onChange={(e) => setAuditActionFilter(e.target.value)}
                      options={[
                        { value: "all", label: "All actions" },
                        ...auditActions.map((a) => ({ value: a, label: a })),
                      ]}
                    />
                  </div>
                </div>

                {filteredAudit.length === 0 ? (
                  <EmptyState
                    title="No audit events"
                    description="Workspace actions and approvals will appear here."
                  />
                ) : (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Time</TableHead>
                        <TableHead>Actor</TableHead>
                        <TableHead>Action</TableHead>
                        <TableHead>Target</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {filteredAudit.map((entry) => (
                        <TableRow key={entry.id}>
                          <TableCell className="text-xs text-muted-foreground">
                            {new Date(entry.created_at).toLocaleString()}
                          </TableCell>
                          <TableCell className="font-medium">
                            {entry.actor}
                          </TableCell>
                          <TableCell>
                            <Badge variant="outline">{entry.action}</Badge>
                          </TableCell>
                          <TableCell className="text-muted-foreground">
                            {entry.target}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          {/* Notification preferences */}
          <TabsContent value="notifications" className="flex flex-col gap-6">
            <Card>
              <CardHeader>
                <CardTitle>Notification preferences</CardTitle>
                <CardDescription>
                  Control how you are notified about approvals, daily digests, failed runs, and spend caps.
                </CardDescription>
              </CardHeader>
              <CardContent className="flex max-w-lg flex-col gap-4">
                {(
                  [
                    ["in_app_approvals", "In-app approval alerts", "Show unread notifications when an approval is waiting."],
                    ["email_approvals", "Email approval alerts", "Send an email with a direct link (no message content in subject)."],
                    ["daily_digest", "Daily digest", "Daily summary of pending approvals waiting for review."],
                    ["run_failed_alerts", "Run failure alerts", "Notify when an agent run fails."],
                    ["spend_cap_alerts", "Spend cap alerts", "Warn when workspace or agent spend reaches 80% of cap."],
                  ] as const
                ).map(([key, label, desc]) => (
                  <label
                    key={key}
                    className="flex items-start justify-between gap-4 rounded-lg border border-border p-3"
                  >
                    <div>
                      <p className="text-sm font-medium">{label}</p>
                      <p className="text-xs text-muted-foreground">{desc}</p>
                    </div>
                    <input
                      type="checkbox"
                      checked={notifPrefs[key]}
                      onChange={(e) =>
                        setNotifPrefs((prev) => ({
                          ...prev,
                          [key]: e.target.checked,
                        }))
                      }
                      className="mt-1 size-4 accent-accent"
                    />
                  </label>
                ))}
                <div>
                  <Button
                    disabled={busy}
                    onClick={async () => {
                      setBusy(true)
                      try {
                        const res = await apiFetch("/notifications/preferences", {
                          method: "PUT",
                          body: JSON.stringify(notifPrefs),
                        })
                        if (!res.ok) {
                          toast({
                            title: "Save failed",
                            description: "Could not update notification preferences.",
                            variant: "error",
                          })
                          return
                        }
                        toast({
                          title: "Preferences saved",
                          description: "Your notification settings were updated.",
                          variant: "success",
                        })
                      } finally {
                        setBusy(false)
                      }
                    }}
                  >
                    Save notification preferences
                  </Button>
                </div>
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      ) : null}

      {/* Create API key modal */}
      <Modal open={newKeyOpen} onOpenChange={setNewKeyOpen}>
        <ModalContent>
          <ModalHeader>
            <ModalTitle>Create API key</ModalTitle>
            <ModalDescription>
              Name this key so you know where it is used.
            </ModalDescription>
          </ModalHeader>
          {createdKeySecret ? (
            <div className="mt-4 flex flex-col gap-2">
              <p className="text-xs text-muted-foreground">
                Copy this key now. You will not be able to view it again.
              </p>
              <pre className="overflow-x-auto rounded-md border border-border bg-surface-subtle p-3 font-mono text-xs">
                {createdKeySecret}
              </pre>
            </div>
          ) : (
            <div className="mt-4">
              <Input
                value={newKeyName}
                onChange={(e) => setNewKeyName(e.target.value)}
                placeholder="Webhook trigger key"
                aria-label="API key name"
              />
            </div>
          )}
          <ModalFooter>
            <ModalClose render={<Button variant="outline" />}>
              {createdKeySecret ? "Done" : "Cancel"}
            </ModalClose>
            {!createdKeySecret ? (
              <Button
                disabled={busy || !newKeyName.trim()}
                onClick={() => void handleCreateApiKey()}
              >
                Create key
              </Button>
            ) : null}
          </ModalFooter>
        </ModalContent>
      </Modal>

      {/* Delete account and data modal */}
      <Modal open={deleteAccountOpen} onOpenChange={setDeleteAccountOpen}>
        <ModalContent>
          <ModalHeader>
            <ModalTitle>Delete account and workspace data</ModalTitle>
            <ModalDescription>
              This permanently deletes your account, agents, runs, approvals, and encrypted connections. Type DELETE to confirm.
            </ModalDescription>
          </ModalHeader>
          <div className="mt-4">
            <Input
              value={deleteConfirmText}
              onChange={(e) => setDeleteConfirmText(e.target.value)}
              placeholder="Type DELETE"
              aria-label="Type DELETE to confirm account deletion"
            />
          </div>
          <ModalFooter>
            <ModalClose render={<Button variant="outline" />}>
              Cancel
            </ModalClose>
            <Button
              variant="destructive"
              disabled={busy || deleteConfirmText !== "DELETE"}
              onClick={() => void handleDeleteAccount()}
            >
              Permanently delete
            </Button>
          </ModalFooter>
        </ModalContent>
      </Modal>
    </div>
  )
}
