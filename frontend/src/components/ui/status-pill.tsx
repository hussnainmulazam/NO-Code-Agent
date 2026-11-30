import * as React from "react"
import { CheckCircle2, Clock, Loader2, XCircle } from "lucide-react"
import { cn } from "cn"

export type RunStatus =
  | "running"
  | "waiting_approval"
  | "succeeded"
  | "failed"

const statusConfig: Record<
  RunStatus,
  { label: string; classes: string; icon: React.ReactNode }
> = {
  running: {
    label: "Running",
    classes:
      "border-status-running-border bg-status-running-bg text-status-running",
    icon: <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />,
  },
  waiting_approval: {
    label: "Waiting approval",
    classes:
      "border-status-warning-border bg-status-warning-bg text-status-warning",
    icon: <Clock className="size-3.5" aria-hidden="true" />,
  },
  succeeded: {
    label: "Succeeded",
    classes:
      "border-status-success-border bg-status-success-bg text-status-success",
    icon: <CheckCircle2 className="size-3.5" aria-hidden="true" />,
  },
  failed: {
    label: "Failed",
    classes:
      "border-status-danger-border bg-status-danger-bg text-status-danger",
    icon: <XCircle className="size-3.5" aria-hidden="true" />,
  },
}

export interface StatusPillProps
  extends React.HTMLAttributes<HTMLSpanElement> {
  status: RunStatus
}

function StatusPill({ status, className, ...props }: StatusPillProps) {
  const cfg = statusConfig[status]
  return (
    <span
      data-slot="status-pill"
      data-status={status}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium",
        cfg.classes,
        className
      )}
      {...props}
    >
      {cfg.icon}
      <span>{cfg.label}</span>
    </span>
  )
}

export { StatusPill }
