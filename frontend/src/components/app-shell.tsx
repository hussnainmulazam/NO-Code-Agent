"use client"

import * as React from "react"
import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"
import {
  Activity,
  Bell,
  Bot,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Command,
  FileText,
  Home,
  LayoutGrid,
  LogOut,
  Menu,
  Moon,
  Plug,
  Plus,
  Settings,
  Sun,
  User,
} from "lucide-react"
import { cn } from "cn"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Drawer,
  DrawerBody,
  DrawerContent,
  DrawerHeader,
  DrawerTitle,
} from "@/components/ui/drawer"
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
  apiFetch,
  getStoredWorkspaceId,
  setStoredWorkspaceId,
} from "@/lib/api-client"
import { createSupabaseBrowserClient } from "@/lib/supabase/client"

export type WorkspaceRole = "owner" | "builder" | "approver" | "viewer"

export interface WorkspaceSummary {
  id: string
  name: string
  role: WorkspaceRole
}

export interface UserProfile {
  id: string
  email: string
  name?: string | null
}

interface WorkspaceContextValue {
  workspaceId: string
  role: WorkspaceRole | null
  workspaces: WorkspaceSummary[]
}

interface NotificationItem {
  id: string
  type: string
  title: string
  body: string
  link_url: string
  read: boolean
  created_at: string
}

const WorkspaceContext = React.createContext<WorkspaceContextValue>({
  workspaceId: "",
  role: null,
  workspaces: [],
})

export function useWorkspace() {
  return React.useContext(WorkspaceContext)
}

interface NavItem {
  label: string
  href: string
  icon: React.ComponentType<{ className?: string }>
  showPendingBadge?: boolean
}

const navItems: NavItem[] = [
  { label: "Home", href: "/home", icon: Home },
  { label: "Agents", href: "/agents", icon: Bot },
  { label: "Approvals", href: "/approvals", icon: CheckSquare, showPendingBadge: true },
  { label: "Runs", href: "/runs", icon: Activity },
  { label: "Connections", href: "/connections", icon: Plug },
  { label: "Templates", href: "/templates", icon: LayoutGrid },
  { label: "Usage", href: "/usage", icon: FileText },
  { label: "Settings", href: "/settings", icon: Settings },
]

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? ""

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  const router = useRouter()

  const [collapsed, setCollapsed] = React.useState(false)
  const [mobileOpen, setMobileOpen] = React.useState(false)
  const [commandOpen, setCommandOpen] = React.useState(false)
  const [commandQuery, setCommandQuery] = React.useState("")
  const [notificationsOpen, setNotificationsOpen] = React.useState(false)
  const [userMenuOpen, setUserMenuOpen] = React.useState(false)
  const [darkMode, setDarkMode] = React.useState(false)

  const [createWsOpen, setCreateWsOpen] = React.useState(false)
  const [newWsName, setNewWsName] = React.useState("")
  const [creatingWs, setCreatingWs] = React.useState(false)
  const [createWsError, setCreateWsError] = React.useState<string | null>(null)

  const [loadingMeta, setLoadingMeta] = React.useState(Boolean(API_BASE_URL))
  const [metaError, setMetaError] = React.useState<string | null>(
    API_BASE_URL ? null : "Backend API URL is not configured."
  )
  const [workspaces, setWorkspaces] = React.useState<WorkspaceSummary[]>([])
  const [selectedWorkspaceId, setSelectedWorkspaceId] = React.useState("")
  const [pendingApprovalsCount, setPendingApprovalsCount] = React.useState<number | null>(null)
  const [notifications, setNotifications] = React.useState<NotificationItem[]>([])
  const [unreadNotificationsCount, setUnreadNotificationsCount] = React.useState(0)
  const [user, setUser] = React.useState<UserProfile | null>(null)

  const fetchShellData = React.useCallback(async () => {
    if (!API_BASE_URL) return
    try {
      const meRes = await apiFetch("/me")
      if (meRes.ok) {
        const meData = (await meRes.json()) as {
          user?: UserProfile
          workspaces?: WorkspaceSummary[]
        }
        setUser(meData.user ?? null)
        const list = meData.workspaces ?? []
        setWorkspaces(list)
        if (list.length === 0) {
          setSelectedWorkspaceId("")
          setStoredWorkspaceId("")
        } else {
          const stored = getStoredWorkspaceId()
          const match = list.find((w) => w.id === stored)
          const activeId = match ? match.id : list[0].id
          setSelectedWorkspaceId(activeId)
          setStoredWorkspaceId(activeId)

          const [approvalsRes, notifRes] = await Promise.all([
            apiFetch("/approvals?filter=pending"),
            apiFetch("/notifications"),
          ])
          if (approvalsRes.ok) {
            const approvalsData = (await approvalsRes.json()) as unknown[]
            setPendingApprovalsCount(
              Array.isArray(approvalsData) ? approvalsData.length : 0
            )
          }
          if (notifRes.ok) {
            const notifData = (await notifRes.json()) as {
              unread_count?: number
              items?: NotificationItem[]
            }
            setNotifications(Array.isArray(notifData.items) ? notifData.items : [])
            setUnreadNotificationsCount(notifData.unread_count ?? 0)
          }
        }
      } else if (meRes.status !== 401) {
        setMetaError("Could not load workspace details.")
      }
    } catch {
      setMetaError("Unable to reach the backend API.")
    } finally {
      setLoadingMeta(false)
    }
  }, [])

  const retryLoadShellData = React.useCallback(() => {
    if (!API_BASE_URL) {
      setMetaError("Backend API URL is not configured.")
      return
    }
    setLoadingMeta(true)
    setMetaError(null)
    void fetchShellData()
  }, [fetchShellData])

  React.useEffect(() => {
    if (!API_BASE_URL) return
    let cancelled = false
    async function run() {
      try {
        const meRes = await apiFetch("/me")
        if (!cancelled && meRes.ok) {
          const meData = (await meRes.json()) as {
            user?: UserProfile
            workspaces?: WorkspaceSummary[]
          }
          setUser(meData.user ?? null)
          const list = meData.workspaces ?? []
          setWorkspaces(list)
          if (list.length === 0) {
            setSelectedWorkspaceId("")
            setStoredWorkspaceId("")
          } else {
            const stored = getStoredWorkspaceId()
            const match = list.find((w) => w.id === stored)
            const activeId = match ? match.id : list[0].id
            setSelectedWorkspaceId(activeId)
            setStoredWorkspaceId(activeId)

            const [approvalsRes, notifRes] = await Promise.all([
              apiFetch("/approvals?filter=pending"),
              apiFetch("/notifications"),
            ])
            if (!cancelled && approvalsRes.ok) {
              const approvalsData = (await approvalsRes.json()) as unknown[]
              setPendingApprovalsCount(
                Array.isArray(approvalsData) ? approvalsData.length : 0
              )
            }
            if (!cancelled && notifRes.ok) {
              const notifData = (await notifRes.json()) as {
                unread_count?: number
                items?: NotificationItem[]
              }
              setNotifications(Array.isArray(notifData.items) ? notifData.items : [])
              setUnreadNotificationsCount(notifData.unread_count ?? 0)
            }
          }
        } else if (!cancelled && meRes.status !== 401) {
          setMetaError("Could not load workspace details.")
        }
      } catch {
        if (!cancelled) {
          setMetaError("Unable to reach the backend API.")
        }
      } finally {
        if (!cancelled) {
          setLoadingMeta(false)
        }
      }
    }
    void run()
    return () => {
      cancelled = true
    }
  }, [])

  React.useEffect(() => {
    const stored = window.localStorage.getItem("handoff-theme")
    const isDark = stored === "dark"
    document.documentElement.classList.toggle("dark", isDark)
    if (isDark) {
      queueMicrotask(() => setDarkMode(true))
    }
  }, [])

  React.useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault()
        setCommandOpen((prev) => !prev)
      }
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [])

  const toggleTheme = () => {
    const next = !darkMode
    setDarkMode(next)
    document.documentElement.classList.toggle("dark", next)
    window.localStorage.setItem("handoff-theme", next ? "dark" : "light")
  }

  const handleWorkspaceChange = (id: string) => {
    setSelectedWorkspaceId(id)
    setStoredWorkspaceId(id)
    window.location.reload()
  }

  const handleCreateWorkspace = async () => {
    if (!API_BASE_URL || !newWsName.trim()) return
    setCreatingWs(true)
    setCreateWsError(null)
    try {
      const res = await apiFetch("/workspaces", {
        method: "POST",
        body: JSON.stringify({ name: newWsName.trim() }),
      })
      if (!res.ok) {
        const err = (await res.json().catch(() => ({}))) as { detail?: string }
        setCreateWsError(err.detail || "Could not create workspace.")
        return
      }
      const created = (await res.json()) as WorkspaceSummary
      setStoredWorkspaceId(created.id)
      setSelectedWorkspaceId(created.id)
      setWorkspaces((prev) => [...prev, created])
      setCreateWsOpen(false)
      setNewWsName("")
      await fetchShellData()
    } catch {
      setCreateWsError("Unable to reach the backend API.")
    } finally {
      setCreatingWs(false)
    }
  }

  const handleLogout = async () => {
    setUserMenuOpen(false)
    setStoredWorkspaceId("")
    const supabase = createSupabaseBrowserClient()
    if (supabase) {
      await supabase.auth.signOut()
    }
    router.push("/login")
    router.refresh()
  }

  const activeWorkspace = workspaces.find((w) => w.id === selectedWorkspaceId)
  const activeRole = activeWorkspace?.role ?? null

  const filteredCommands = navItems.filter((item) =>
    item.label.toLowerCase().includes(commandQuery.trim().toLowerCase())
  )

  const renderNavLinks = (isCollapsed: boolean, onNavigate?: () => void) => (
    <nav aria-label="Primary navigation" className="flex flex-1 flex-col gap-1 p-2">
      {navItems.map((item) => {
        const Icon = item.icon
        const isActive =
          item.href === "/home"
            ? pathname === "/home"
            : pathname.startsWith(item.href)
        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            title={isCollapsed ? item.label : undefined}
            aria-current={isActive ? "page" : undefined}
            className={cn(
              "flex items-center justify-between rounded-md px-3 py-2 text-sm font-medium transition-colors outline-none",
              "focus-visible:ring-3 focus-visible:ring-sidebar-ring/40",
              isActive
                ? "bg-sidebar-accent text-sidebar-accent-foreground"
                : "text-sidebar-foreground/80 hover:bg-sidebar-accent/60 hover:text-sidebar-foreground",
              isCollapsed && "justify-center px-2"
            )}
          >
            <span className="flex items-center gap-3">
              <Icon className="size-4 shrink-0" aria-hidden="true" />
              {!isCollapsed ? <span>{item.label}</span> : null}
            </span>
            {!isCollapsed &&
            item.showPendingBadge &&
            pendingApprovalsCount !== null &&
            pendingApprovalsCount > 0 ? (
              <Badge variant="accent" aria-label={`${pendingApprovalsCount} pending approvals`}>
                {pendingApprovalsCount}
              </Badge>
            ) : null}
          </Link>
        )
      })}
    </nav>
  )

  return (
    <WorkspaceContext.Provider
      value={{
        workspaceId: selectedWorkspaceId,
        role: activeRole,
        workspaces,
      }}
    >
      <div className="flex min-h-screen bg-background text-foreground">
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-sm focus:font-medium focus:text-primary-foreground"
        >
          Skip to content
        </a>

        {/* Desktop collapsible sidebar */}
        <aside
          className={cn(
            "hidden shrink-0 flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground transition-[width] duration-200 md:flex",
            collapsed ? "w-16" : "w-60"
          )}
        >
          <div
            className={cn(
              "flex h-14 items-center border-b border-sidebar-border px-3",
              collapsed ? "justify-center" : "justify-between"
            )}
          >
            {!collapsed ? (
              <Link
                href="/"
                className="text-base font-semibold tracking-tight text-sidebar-foreground"
              >
                Handoff
              </Link>
            ) : null}
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={() => setCollapsed((prev) => !prev)}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              aria-expanded={!collapsed}
            >
              {collapsed ? (
                <ChevronRight className="size-4" />
              ) : (
                <ChevronLeft className="size-4" />
              )}
            </Button>
          </div>

          {renderNavLinks(collapsed)}
        </aside>

        {/* Mobile navigation drawer */}
        <Drawer open={mobileOpen} onOpenChange={setMobileOpen}>
          <DrawerContent className="left-0 right-auto max-w-xs border-r border-l-0">
            <DrawerHeader>
              <DrawerTitle>Handoff</DrawerTitle>
            </DrawerHeader>
            <DrawerBody className="px-0">
              {renderNavLinks(false, () => setMobileOpen(false))}
            </DrawerBody>
          </DrawerContent>
        </Drawer>

        {/* Main content area */}
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b border-border bg-surface px-4 md:px-6">
            <div className="flex items-center gap-2">
              <Button
                variant="ghost"
                size="icon-sm"
                className="md:hidden"
                onClick={() => setMobileOpen(true)}
                aria-label="Open navigation menu"
              >
                <Menu className="size-4" />
              </Button>

              {/* Workspace switcher + Create */}
              <div className="w-40 sm:w-52">
                {loadingMeta ? (
                  <Skeleton className="h-9 w-full" />
                ) : workspaces.length > 0 ? (
                  <Select
                    aria-label="Select workspace"
                    value={selectedWorkspaceId}
                    onChange={(e) => handleWorkspaceChange(e.target.value)}
                    options={workspaces.map((ws) => ({
                      value: ws.id,
                      label: `${ws.name} (${ws.role})`,
                    }))}
                  />
                ) : (
                  <span className="text-xs text-muted-foreground">
                    {metaError ? "API offline" : "No workspace"}
                  </span>
                )}
              </div>

              <Button
                variant="outline"
                size="icon-sm"
                onClick={() => setCreateWsOpen(true)}
                aria-label="Create workspace"
                title="Create workspace"
              >
                <Plus className="size-4" />
              </Button>
            </div>

            <div className="flex items-center gap-2">
              {/* Cmd+K command palette trigger */}
              <Button
                variant="outline"
                size="sm"
                onClick={() => setCommandOpen(true)}
                aria-label="Open command palette"
                className="hidden sm:inline-flex"
              >
                <Command className="size-3.5" aria-hidden="true" />
                <span>Search</span>
                <kbd className="ml-1 rounded border border-border bg-surface-subtle px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
                  Ctrl+K
                </kbd>
              </Button>
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={() => setCommandOpen(true)}
                aria-label="Open command palette"
                className="sm:hidden"
              >
                <Command className="size-4" />
              </Button>

              {/* Notifications */}
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={() => setNotificationsOpen(true)}
                aria-label="Open notifications"
                className="relative"
              >
                <Bell className="size-4" />
                {unreadNotificationsCount > 0 ||
                (pendingApprovalsCount !== null && pendingApprovalsCount > 0) ? (
                  <span
                    aria-hidden="true"
                    className="absolute top-1.5 right-1.5 size-2 rounded-full bg-status-warning"
                  />
                ) : null}
              </Button>

              {/* Dark mode toggle */}
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={toggleTheme}
                aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"}
              >
                {darkMode ? (
                  <Sun className="size-4" />
                ) : (
                  <Moon className="size-4" />
                )}
              </Button>

              {/* User menu */}
              <div className="relative">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setUserMenuOpen((prev) => !prev)}
                  aria-expanded={userMenuOpen}
                  aria-haspopup="menu"
                >
                  <User className="size-4" aria-hidden="true" />
                  <span className="hidden max-w-28 truncate sm:inline">
                    {user?.name || user?.email || "Account"}
                  </span>
                </Button>

                {userMenuOpen ? (
                  <div
                    role="menu"
                    className="absolute right-0 mt-2 w-56 rounded-lg border border-border bg-card p-2 shadow-md"
                  >
                    <div className="border-b border-border px-2 py-2">
                      <p className="truncate text-sm font-medium">
                        {user?.name || "Account"}
                      </p>
                      <p className="truncate text-xs text-muted-foreground">
                        {user?.email || "Not signed in"}
                      </p>
                      {activeRole ? (
                        <p className="mt-1 text-[11px] text-muted-foreground">
                          Role: {activeRole}
                        </p>
                      ) : null}
                    </div>
                    <div className="mt-1 flex flex-col gap-1">
                      <Link
                        href="/settings"
                        role="menuitem"
                        onClick={() => setUserMenuOpen(false)}
                        className="rounded-md px-2 py-1.5 text-sm hover:bg-muted"
                      >
                        Settings
                      </Link>
                      <Link
                        href="/docs"
                        role="menuitem"
                        onClick={() => setUserMenuOpen(false)}
                        className="rounded-md px-2 py-1.5 text-sm hover:bg-muted"
                      >
                        Docs
                      </Link>
                      <button
                        type="button"
                        role="menuitem"
                        onClick={() => void handleLogout()}
                        className="flex items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm text-destructive hover:bg-muted"
                      >
                        <LogOut className="size-3.5" />
                        Sign out
                      </button>
                    </div>
                  </div>
                ) : null}
              </div>
            </div>
          </header>

          <main id="main-content" className="flex-1 p-4 md:p-6">
            {loadingMeta ? (
              <div className="mx-auto max-w-4xl space-y-4">
                <Skeleton className="h-9 w-56" />
                <Skeleton className="h-44 w-full" />
              </div>
            ) : !metaError && workspaces.length === 0 ? (
              <div className="mx-auto mt-10 max-w-md">
                <Card>
                  <CardHeader>
                    <CardTitle>Create your workspace</CardTitle>
                    <CardDescription>
                      Name your first workspace to start building agents, runs, and approvals.
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <form
                      onSubmit={(e) => {
                        e.preventDefault()
                        void handleCreateWorkspace()
                      }}
                      className="flex flex-col gap-4"
                    >
                      <div className="flex flex-col gap-1.5">
                        <label htmlFor="first-ws-name" className="text-sm font-medium">
                          Workspace name
                        </label>
                        <Input
                          id="first-ws-name"
                          required
                          autoFocus
                          value={newWsName}
                          onChange={(e) => setNewWsName(e.target.value)}
                          placeholder="e.g. Acme Operations"
                        />
                      </div>
                      {createWsError ? (
                        <p className="text-sm text-destructive" role="alert">
                          {createWsError}
                        </p>
                      ) : null}
                      <Button
                        type="submit"
                        disabled={creatingWs || !newWsName.trim()}
                      >
                        {creatingWs ? "Creating..." : "Create workspace"}
                      </Button>
                    </form>
                  </CardContent>
                </Card>
              </div>
            ) : (
              children
            )}
          </main>
        </div>

        {/* Create workspace modal */}
        <Modal open={createWsOpen} onOpenChange={setCreateWsOpen}>
          <ModalContent>
            <ModalHeader>
              <ModalTitle>Create workspace</ModalTitle>
              <ModalDescription>
                Workspaces isolate agents, runs, connections, and approvals.
              </ModalDescription>
            </ModalHeader>
            <div className="mt-4">
              <Input
                value={newWsName}
                onChange={(e) => setNewWsName(e.target.value)}
                placeholder="Operations team"
                aria-label="Workspace name"
              />
            </div>
            <ModalFooter>
              <ModalClose render={<Button variant="outline" />}>
                Cancel
              </ModalClose>
              <Button
                disabled={creatingWs || !newWsName.trim()}
                onClick={() => void handleCreateWorkspace()}
              >
                {creatingWs ? "Creating..." : "Create"}
              </Button>
            </ModalFooter>
          </ModalContent>
        </Modal>

        {/* Cmd+K Command Palette Modal */}
        <Modal open={commandOpen} onOpenChange={setCommandOpen}>
          <ModalContent className="max-w-lg">
            <ModalHeader>
              <ModalTitle>Jump to</ModalTitle>
              <ModalDescription>
                Navigate to any section or run a quick action.
              </ModalDescription>
            </ModalHeader>
            <div className="mt-4 flex flex-col gap-3">
              <Input
                autoFocus
                placeholder="Type a page name..."
                value={commandQuery}
                onChange={(e) => setCommandQuery(e.target.value)}
                aria-label="Search navigation commands"
              />
              <div className="flex max-h-64 flex-col gap-1 overflow-y-auto">
                {filteredCommands.length > 0 ? (
                  filteredCommands.map((item) => {
                    const Icon = item.icon
                    return (
                      <button
                        key={item.href}
                        type="button"
                        onClick={() => {
                          setCommandOpen(false)
                          setCommandQuery("")
                          router.push(item.href)
                        }}
                        className="flex items-center justify-between rounded-md px-3 py-2 text-left text-sm hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        <span className="flex items-center gap-3">
                          <Icon className="size-4 text-muted-foreground" />
                          <span>{item.label}</span>
                        </span>
                        <span className="font-mono text-xs text-muted-foreground">
                          {item.href}
                        </span>
                      </button>
                    )
                  })
                ) : (
                  <p className="px-3 py-4 text-center text-sm text-muted-foreground">
                    No matching pages.
                  </p>
                )}
              </div>
            </div>
          </ModalContent>
        </Modal>

        {/* Notifications Drawer */}
        <Drawer open={notificationsOpen} onOpenChange={setNotificationsOpen}>
          <DrawerContent>
            <DrawerHeader className="flex flex-row items-center justify-between gap-2">
              <DrawerTitle>Notifications</DrawerTitle>
              <div className="flex items-center gap-2">
                {unreadNotificationsCount > 0 ? (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={async () => {
                      await apiFetch("/notifications/read-all", { method: "POST" })
                      setNotifications((prev) => prev.map((n) => ({ ...n, read: true })))
                      setUnreadNotificationsCount(0)
                    }}
                  >
                    Mark all read
                  </Button>
                ) : null}
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setNotificationsOpen(false)
                    router.push("/settings")
                  }}
                >
                  Preferences
                </Button>
              </div>
            </DrawerHeader>
            <DrawerBody>
              {metaError ? (
                <EmptyState
                  icon={<Bell className="size-5" />}
                  title="Could not load notifications"
                  description={metaError}
                  action={
                    <Button variant="outline" onClick={retryLoadShellData}>
                      Retry
                    </Button>
                  }
                />
              ) : notifications.length > 0 ? (
                <div className="flex flex-col gap-2">
                  {notifications.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={async () => {
                        if (!item.read) {
                          await apiFetch(`/notifications/${item.id}/read`, {
                            method: "POST",
                          })
                          setNotifications((prev) =>
                            prev.map((n) =>
                              n.id === item.id ? { ...n, read: true } : n
                            )
                          )
                          setUnreadNotificationsCount((c) => Math.max(0, c - 1))
                        }
                        setNotificationsOpen(false)
                        router.push(item.link_url)
                      }}
                      className={`flex flex-col gap-1 rounded-lg border p-3 text-left transition hover:bg-muted/60 ${
                        item.read ? "border-border opacity-75" : "border-accent/40 bg-accent/5"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-medium">{item.title}</span>
                        {!item.read ? <Badge variant="accent">New</Badge> : null}
                      </div>
                      <p className="text-xs text-muted-foreground">{item.body}</p>
                    </button>
                  ))}
                </div>
              ) : pendingApprovalsCount && pendingApprovalsCount > 0 ? (
                <div className="flex flex-col gap-3">
                  <p className="text-sm">
                    You have {pendingApprovalsCount} pending approval(s) waiting for review.
                  </p>
                  <Button
                    onClick={() => {
                      setNotificationsOpen(false)
                      router.push("/approvals")
                    }}
                  >
                    Open Approval Inbox
                  </Button>
                </div>
              ) : (
                <EmptyState
                  icon={<Bell className="size-5" />}
                  title="You are caught up"
                  description="Pending approvals, digests, run failures, and spend alerts will appear here."
                />
              )}
            </DrawerBody>
          </DrawerContent>
        </Drawer>
      </div>
    </WorkspaceContext.Provider>
  )
}
