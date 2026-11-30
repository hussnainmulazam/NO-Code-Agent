"use client"

import * as React from "react"
import { Inbox, Moon, Plus, Sun } from "lucide-react"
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
import {
  Drawer,
  DrawerBody,
  DrawerClose,
  DrawerContent,
  DrawerDescription,
  DrawerFooter,
  DrawerHeader,
  DrawerTitle,
  DrawerTrigger,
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
  ModalTrigger,
} from "@/components/ui/modal"
import { Select } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { StatusPill } from "@/components/ui/status-pill"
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

const colorTokens = [
  { name: "Background", swatch: "bg-background", token: "--background" },
  { name: "Surface", swatch: "bg-surface", token: "--surface" },
  { name: "Surface subtle", swatch: "bg-surface-subtle", token: "--surface-subtle" },
  { name: "Border", swatch: "bg-border", token: "--border" },
  { name: "Primary accent", swatch: "bg-primary", token: "--primary" },
  { name: "Success (status)", swatch: "bg-status-success", token: "--status-success" },
  { name: "Warning (status)", swatch: "bg-status-warning", token: "--status-warning" },
  { name: "Danger (status)", swatch: "bg-status-danger", token: "--status-danger" },
]

const spacingScale = [
  { label: "8px", varName: "--space-1", widthClass: "w-2" },
  { label: "16px", varName: "--space-2", widthClass: "w-4" },
  { label: "24px", varName: "--space-3", widthClass: "w-6" },
  { label: "32px", varName: "--space-4", widthClass: "w-8" },
  { label: "48px", varName: "--space-6", widthClass: "w-12" },
  { label: "64px", varName: "--space-8", widthClass: "w-16" },
]

export default function DesignSystemPage() {
  const { toast } = useToast()
  const [darkMode, setDarkMode] = React.useState(false)
  const [selectedRole, setSelectedRole] = React.useState("approver")

  const toggleTheme = () => {
    const next = !darkMode
    setDarkMode(next)
    document.documentElement.classList.toggle("dark", next)
  }

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="sticky top-0 z-30 border-b border-border bg-surface/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div>
            <h1 className="text-lg font-semibold tracking-tight">
              Handoff Design System
            </h1>
            <p className="text-sm text-muted-foreground">
              Calm slate surfaces, single accent, status-only color tokens.
            </p>
          </div>
          <Button
            variant="outline"
            onClick={toggleTheme}
            aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"}
          >
            {darkMode ? (
              <>
                <Sun className="size-4" />
                Light mode
              </>
            ) : (
              <>
                <Moon className="size-4" />
                Dark mode
              </>
            )}
          </Button>
        </div>
      </header>

      <main className="mx-auto flex max-w-6xl flex-col gap-12 px-6 py-8">
        {/* Colors */}
        <section aria-labelledby="section-colors" className="flex flex-col gap-4">
          <div>
            <h2 id="section-colors" className="text-xl font-semibold tracking-tight">
              Color tokens
            </h2>
            <p className="text-sm text-muted-foreground">
              Neutral slate base, one cobalt accent, and green/amber/red reserved for status.
            </p>
          </div>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            {colorTokens.map((item) => (
              <Card key={item.token}>
                <CardContent className="flex items-center gap-3 pt-6">
                  <div
                    className={`size-10 shrink-0 rounded-md border border-border ${item.swatch}`}
                  />
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">{item.name}</p>
                    <p className="truncate font-mono text-xs text-muted-foreground">
                      {item.token}
                    </p>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        </section>

        {/* Typography & Spacing */}
        <section aria-labelledby="section-foundations" className="grid gap-6 md:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle id="section-foundations">Type scale</CardTitle>
              <CardDescription>Geist Sans for UI and Geist Mono for tokens.</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <p className="text-2xl font-semibold tracking-tight">Page heading (24px)</p>
              <p className="text-xl font-semibold tracking-tight">Section heading (20px)</p>
              <p className="text-base font-semibold">Card title (16px)</p>
              <p className="text-sm">Body copy for workflow descriptions (14px)</p>
              <p className="text-xs text-muted-foreground">Caption and helper text (12px)</p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>8pt spacing, radius, and shadows</CardTitle>
              <CardDescription>Consistent spatial rhythm and elevation.</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <div className="flex flex-col gap-2">
                {spacingScale.map((sp) => (
                  <div key={sp.varName} className="flex items-center gap-3">
                    <span className="w-16 font-mono text-xs text-muted-foreground">
                      {sp.label}
                    </span>
                    <div className={`h-3 rounded-sm bg-primary ${sp.widthClass}`} />
                  </div>
                ))}
              </div>
              <div className="flex flex-wrap gap-3 pt-2">
                <div className="rounded-sm border border-border bg-surface-subtle px-3 py-2 text-xs shadow-xs">
                  radius-sm / shadow-xs
                </div>
                <div className="rounded-md border border-border bg-surface-subtle px-3 py-2 text-xs shadow-sm">
                  radius-md / shadow-sm
                </div>
                <div className="rounded-lg border border-border bg-surface-subtle px-3 py-2 text-xs shadow-md">
                  radius-lg / shadow-md
                </div>
              </div>
            </CardContent>
          </Card>
        </section>

        {/* Buttons & Status Pills & Badges */}
        <section aria-labelledby="section-actions" className="grid gap-6 md:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle id="section-actions">Buttons</CardTitle>
              <CardDescription>Primary, secondary, outline, ghost, and destructive.</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-wrap items-center gap-3">
              <Button>Save workflow</Button>
              <Button variant="secondary">Save draft</Button>
              <Button variant="outline">Cancel</Button>
              <Button variant="ghost">Details</Button>
              <Button variant="destructive">Reject step</Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Status pills and badges</CardTitle>
              <CardDescription>Four run states plus neutral and accent badges.</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <div className="flex flex-wrap items-center gap-2">
                <StatusPill status="running" />
                <StatusPill status="waiting_approval" />
                <StatusPill status="succeeded" />
                <StatusPill status="failed" />
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Badge>Default</Badge>
                <Badge variant="accent">Published</Badge>
                <Badge variant="outline">Draft</Badge>
              </div>
            </CardContent>
          </Card>
        </section>

        {/* Form controls */}
        <section aria-labelledby="section-inputs">
          <Card>
            <CardHeader>
              <CardTitle id="section-inputs">Inputs and Select</CardTitle>
              <CardDescription>Accessible form controls with error states.</CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-3">
              <div className="flex flex-col gap-1.5">
                <label htmlFor="agent-name" className="text-sm font-medium">
                  Agent name
                </label>
                <Input id="agent-name" placeholder="Enter agent name" />
              </div>
              <div className="flex flex-col gap-1.5">
                <label htmlFor="agent-error" className="text-sm font-medium">
                  Invalid field
                </label>
                <Input
                  id="agent-error"
                  defaultValue="Missing required recipient"
                  error
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <label htmlFor="role-select" className="text-sm font-medium">
                  Workspace role
                </label>
                <Select
                  id="role-select"
                  value={selectedRole}
                  onChange={(e) => setSelectedRole(e.target.value)}
                  options={[
                    { value: "owner", label: "Owner" },
                    { value: "approver", label: "Approver" },
                  ]}
                />
              </div>
            </CardContent>
          </Card>
        </section>

        {/* Tabs & Table */}
        <section aria-labelledby="section-data" className="flex flex-col gap-4">
          <h2 id="section-data" className="text-xl font-semibold tracking-tight">
            Tabs and Table
          </h2>
          <Tabs defaultValue="components">
            <TabsList>
              <TabsTrigger value="components">Step types</TabsTrigger>
              <TabsTrigger value="skeleton">Loading state</TabsTrigger>
              <TabsTrigger value="empty">Empty state</TabsTrigger>
            </TabsList>

            <TabsContent value="components">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Step type</TableHead>
                    <TableHead>Default policy</TableHead>
                    <TableHead>Sample status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  <TableRow>
                    <TableCell className="font-medium">Trigger</TableCell>
                    <TableCell>Automatic</TableCell>
                    <TableCell>
                      <StatusPill status="succeeded" />
                    </TableCell>
                  </TableRow>
                  <TableRow>
                    <TableCell className="font-medium">AI task</TableCell>
                    <TableCell>Automatic</TableCell>
                    <TableCell>
                      <StatusPill status="running" />
                    </TableCell>
                  </TableRow>
                  <TableRow>
                    <TableCell className="font-medium">Human approval</TableCell>
                    <TableCell>Always ask</TableCell>
                    <TableCell>
                      <StatusPill status="waiting_approval" />
                    </TableCell>
                  </TableRow>
                  <TableRow>
                    <TableCell className="font-medium">Tool action</TableCell>
                    <TableCell>Requires approval for external sends</TableCell>
                    <TableCell>
                      <StatusPill status="failed" />
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            </TabsContent>

            <TabsContent value="skeleton">
              <Card>
                <CardHeader>
                  <Skeleton className="h-5 w-48" />
                  <Skeleton className="h-4 w-72" />
                </CardHeader>
                <CardContent className="flex flex-col gap-3">
                  <Skeleton className="h-9 w-full" />
                  <Skeleton className="h-9 w-full" />
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="empty">
              <EmptyState
                icon={<Inbox className="size-5" />}
                title="No approvals waiting"
                description="When an agent reaches a step that needs your sign-off, it will appear here."
                action={
                  <Button>
                    <Plus className="size-4" />
                    Create an agent
                  </Button>
                }
              />
            </TabsContent>
          </Tabs>
        </section>

        {/* Overlays & Toasts */}
        <section aria-labelledby="section-overlays">
          <Card>
            <CardHeader>
              <CardTitle id="section-overlays">Modal, Drawer, and Toast</CardTitle>
              <CardDescription>
                Focus-managed overlays and accessible status notifications.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-wrap items-center gap-3">
              <Modal>
                <ModalTrigger render={<Button variant="outline" />}>
                  Open modal
                </ModalTrigger>
                <ModalContent>
                  <ModalHeader>
                    <ModalTitle>Confirm approval</ModalTitle>
                    <ModalDescription>
                      Review the outgoing action before resuming the workflow.
                    </ModalDescription>
                  </ModalHeader>
                  <ModalFooter>
                    <ModalClose render={<Button variant="outline" />}>
                      Cancel
                    </ModalClose>
                    <ModalClose
                      render={<Button />}
                      onClick={() =>
                        toast({
                          title: "Approval recorded",
                          description: "The agent will continue from this step.",
                          variant: "success",
                        })
                      }
                    >
                      Approve
                    </ModalClose>
                  </ModalFooter>
                </ModalContent>
              </Modal>

              <Drawer>
                <DrawerTrigger render={<Button variant="outline" />}>
                  Open drawer
                </DrawerTrigger>
                <DrawerContent>
                  <DrawerHeader>
                    <DrawerTitle>Step details</DrawerTitle>
                    <DrawerDescription>
                      Inspect inputs, outputs, and policy rules for this step.
                    </DrawerDescription>
                  </DrawerHeader>
                  <DrawerBody>
                    <p className="text-sm text-muted-foreground">
                      Use the drawer for secondary inspection without leaving the current list.
                    </p>
                  </DrawerBody>
                  <DrawerFooter>
                    <DrawerClose render={<Button variant="outline" />}>
                      Close
                    </DrawerClose>
                  </DrawerFooter>
                </DrawerContent>
              </Drawer>

              <Button
                variant="secondary"
                onClick={() =>
                  toast({
                    title: "Draft saved",
                    description: "Your workflow changes are stored.",
                    variant: "default",
                  })
                }
              >
                Neutral toast
              </Button>
              <Button
                variant="secondary"
                onClick={() =>
                  toast({
                    title: "Waiting for approval",
                    description: "An approver needs to review this step.",
                    variant: "warning",
                  })
                }
              >
                Warning toast
              </Button>
              <Button
                variant="secondary"
                onClick={() =>
                  toast({
                    title: "Action failed",
                    description: "Check the step log and retry.",
                    variant: "error",
                  })
                }
              >
                Error toast
              </Button>
            </CardContent>
            <CardFooter className="text-xs text-muted-foreground">
              All interactive elements support keyboard navigation and Escape to close.
            </CardFooter>
          </Card>
        </section>
      </main>
    </div>
  )
}
