from datetime import datetime, timezone
from enum import Enum
from uuid import UUID, uuid4

from sqlalchemy import JSON, Column, DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class WorkspaceRole(str, Enum):
    owner = "owner"
    builder = "builder"
    approver = "approver"
    viewer = "viewer"


class Profile(SQLModel, table=True):
    __tablename__ = "profiles"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    email: str = Field(index=True, unique=True, nullable=False)
    name: str | None = Field(default=None)
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class Workspace(SQLModel, table=True):
    __tablename__ = "workspaces"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    name: str = Field(nullable=False)
    spend_cap_usd: float = Field(default=25.0, nullable=False)
    max_steps_per_run: int = Field(default=25, nullable=False)
    rate_limit_per_minute: int = Field(default=60, nullable=False)
    global_paused: bool = Field(default=False, nullable=False)
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class Membership(SQLModel, table=True):
    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", name="uq_membership_workspace_user"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(
        foreign_key="workspaces.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    user_id: UUID = Field(
        foreign_key="profiles.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    role: WorkspaceRole = Field(default=WorkspaceRole.viewer, nullable=False)
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class AgentStatus(str, Enum):
    draft = "draft"
    live = "live"
    paused = "paused"


class AgentVersionStatus(str, Enum):
    draft = "draft"
    published = "published"


class Agent(SQLModel, table=True):
    __tablename__ = "agents"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(
        foreign_key="workspaces.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    name: str = Field(nullable=False)
    description: str | None = Field(default=None)
    status: AgentStatus = Field(default=AgentStatus.draft, nullable=False)
    spend_cap_usd: float | None = Field(default=None)
    deleted_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class AgentVersion(SQLModel, table=True):
    __tablename__ = "agent_versions"
    __table_args__ = (
        UniqueConstraint("agent_id", "version_number", name="uq_agent_version_number"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(
        foreign_key="workspaces.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    agent_id: UUID = Field(
        foreign_key="agents.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    version_number: int = Field(nullable=False)
    status: AgentVersionStatus = Field(
        default=AgentVersionStatus.draft, nullable=False
    )
    workflow_json: dict = Field(sa_column=Column(JSON, nullable=False))
    published_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class RunStatus(str, Enum):
    queued = "queued"
    running = "running"
    waiting_approval = "waiting_approval"
    paused_retry = "paused_retry"
    succeeded = "succeeded"
    failed = "failed"
    cancelled = "cancelled"
    dead_letter = "dead_letter"


class JobStatus(str, Enum):
    queued = "queued"
    running = "running"
    completed = "completed"
    failed = "failed"
    dead_letter = "dead_letter"
    cancelled = "cancelled"


class Run(SQLModel, table=True):
    __tablename__ = "runs"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "agent_id",
            "idempotency_key",
            name="uq_run_idempotency",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(
        foreign_key="workspaces.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    agent_id: UUID = Field(
        foreign_key="agents.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    agent_version_id: UUID = Field(
        foreign_key="agent_versions.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    status: RunStatus = Field(default=RunStatus.queued, nullable=False)
    idempotency_key: str | None = Field(default=None, index=True)
    input_payload: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    max_steps: int = Field(default=25, nullable=False)
    timeout_seconds: int = Field(default=300, nullable=False)
    error_message: str | None = Field(default=None)
    cost_usd: float = Field(default=0.0, nullable=False)
    cancelled_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class RunStep(SQLModel, table=True):
    __tablename__ = "run_steps"
    __table_args__ = (
        UniqueConstraint("run_id", "step_id", name="uq_run_step_idempotency"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(
        foreign_key="workspaces.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    run_id: UUID = Field(
        foreign_key="runs.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    step_id: str = Field(nullable=False)
    step_index: int = Field(nullable=False)
    title: str = Field(nullable=False)
    step_type: str = Field(nullable=False)
    status: RunStatus = Field(default=RunStatus.running, nullable=False)
    idempotency_key: str = Field(nullable=False)
    inputs: dict | None = Field(default=None, sa_column=Column(JSON, nullable=True))
    outputs: dict | None = Field(default=None, sa_column=Column(JSON, nullable=True))
    tool_calls: list | None = Field(default=None, sa_column=Column(JSON, nullable=True))
    model_used: str | None = Field(default=None)
    tokens_total: int | None = Field(default=None)
    cost_usd: float | None = Field(default=None)
    latency_ms: int | None = Field(default=None)
    error_message: str | None = Field(default=None)
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class Job(SQLModel, table=True):
    __tablename__ = "jobs"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(
        foreign_key="workspaces.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    run_id: UUID = Field(
        foreign_key="runs.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    status: JobStatus = Field(default=JobStatus.queued, index=True, nullable=False)
    attempts: int = Field(default=0, nullable=False)
    max_attempts: int = Field(default=3, nullable=False)
    available_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False, index=True),
    )
    lease_expires_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True, index=True),
    )
    locked_by: str | None = Field(default=None)
    last_error: str | None = Field(default=None)
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class UsageLedger(SQLModel, table=True):
    __tablename__ = "usage_ledger"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(
        foreign_key="workspaces.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    run_id: UUID | None = Field(
        default=None,
        foreign_key="runs.id",
        index=True,
        nullable=True,
        ondelete="SET NULL",
    )
    agent_id: UUID | None = Field(
        default=None,
        foreign_key="agents.id",
        index=True,
        nullable=True,
        ondelete="SET NULL",
    )
    task_type: str = Field(nullable=False)
    model: str = Field(nullable=False)
    prompt_tokens: int = Field(default=0, nullable=False)
    completion_tokens: int = Field(default=0, nullable=False)
    total_tokens: int = Field(default=0, nullable=False)
    cost_usd: float = Field(default=0.0, nullable=False)
    success: bool = Field(default=True, nullable=False)
    friendly_error: str | None = Field(default=None)
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )




class ConnectionStatus(str, Enum):
    connected = "connected"
    needs_reconnect = "needs_reconnect"
    disconnected = "disconnected"


class Connection(SQLModel, table=True):
    __tablename__ = "connections"
    __table_args__ = (
        UniqueConstraint("workspace_id", "provider", name="uq_connection_workspace_provider"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(
        foreign_key="workspaces.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    provider: str = Field(nullable=False)
    name: str = Field(nullable=False)
    status: ConnectionStatus = Field(default=ConnectionStatus.disconnected, nullable=False)
    encrypted_access_token: str | None = Field(default=None)
    encrypted_refresh_token: str | None = Field(default=None)
    token_expires_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    scopes: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class TriggerType(str, Enum):
    manual = "manual"
    schedule = "schedule"
    webhook = "webhook"
    gmail = "gmail"


class Trigger(SQLModel, table=True):
    __tablename__ = "triggers"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(
        foreign_key="workspaces.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    agent_id: UUID = Field(
        foreign_key="agents.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    trigger_type: TriggerType = Field(nullable=False)
    enabled: bool = Field(default=True, nullable=False)
    cron_expression: str | None = Field(default=None)
    encrypted_webhook_secret: str | None = Field(default=None)
    gmail_label: str | None = Field(default=None)
    gmail_last_history_id: str | None = Field(default=None)
    last_error: str | None = Field(default=None)
    last_failed_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class TriggerEvent(SQLModel, table=True):
    __tablename__ = "trigger_events"
    __table_args__ = (
        UniqueConstraint("trigger_id", "event_id", name="uq_trigger_event_dedupe"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(
        foreign_key="workspaces.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    trigger_id: UUID = Field(
        foreign_key="triggers.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    event_id: str = Field(nullable=False)
    run_id: UUID | None = Field(
        default=None,
        foreign_key="runs.id",
        index=True,
        nullable=True,
        ondelete="SET NULL",
    )
    status: str = Field(default="accepted", nullable=False)
    error_message: str | None = Field(default=None)
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )




class ApprovalStatus(str, Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    expired = "expired"


class Approval(SQLModel, table=True):
    __tablename__ = "approvals"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(
        foreign_key="workspaces.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    run_id: UUID = Field(
        foreign_key="runs.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    step_id: str = Field(nullable=False)
    agent_name: str = Field(nullable=False)
    action_type: str = Field(nullable=False)
    proposed_action: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    rendered_preview: str = Field(nullable=False)
    reason: str = Field(nullable=False)
    status: ApprovalStatus = Field(default=ApprovalStatus.pending, index=True, nullable=False)
    decided_by: UUID | None = Field(
        default=None,
        foreign_key="profiles.id",
        nullable=True,
        ondelete="SET NULL",
    )
    decided_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    decision_reason: str | None = Field(default=None)
    edited_payload: str | None = Field(default=None)
    deadline: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    reminded_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    escalated_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class AuditLog(SQLModel, table=True):
    __tablename__ = "audit_log"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(
        foreign_key="workspaces.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    actor_id: UUID | None = Field(
        default=None,
        foreign_key="profiles.id",
        nullable=True,
        ondelete="SET NULL",
    )
    actor_email: str = Field(nullable=False)
    action: str = Field(nullable=False)
    target: str = Field(nullable=False)
    details: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )




class Template(SQLModel, table=True):
    __tablename__ = "templates"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    slug: str = Field(index=True, unique=True, nullable=False)
    name: str = Field(nullable=False)
    description: str = Field(nullable=False)
    category: str = Field(nullable=False)
    workflow_json: dict = Field(sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )




class ApiKey(SQLModel, table=True):
    __tablename__ = "api_keys"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(
        foreign_key="workspaces.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    name: str = Field(nullable=False)
    prefix: str = Field(nullable=False)
    hashed_key: str = Field(nullable=False)
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )

class NotificationType(str, Enum):
    approval_waiting = "approval_waiting"
    daily_digest = "daily_digest"
    run_failed = "run_failed"
    spend_cap_close = "spend_cap_close"


class Notification(SQLModel, table=True):
    __tablename__ = "notifications"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(
        foreign_key="workspaces.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    user_id: UUID = Field(
        foreign_key="profiles.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    type: NotificationType = Field(nullable=False, index=True)
    title: str = Field(nullable=False)
    body: str = Field(nullable=False)
    link_url: str = Field(nullable=False)
    approval_id: UUID | None = Field(default=None, index=True)
    run_id: UUID | None = Field(default=None, index=True)
    email_sent: bool = Field(default=False, nullable=False)
    email_subject: str | None = Field(default=None)
    read_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class NotificationPreference(SQLModel, table=True):
    __tablename__ = "notification_preferences"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "user_id",
            name="uq_notification_pref_workspace_user",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(
        foreign_key="workspaces.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    user_id: UUID = Field(
        foreign_key="profiles.id",
        index=True,
        nullable=False,
        ondelete="CASCADE",
    )
    in_app_approvals: bool = Field(default=True, nullable=False)
    email_approvals: bool = Field(default=True, nullable=False)
    daily_digest: bool = Field(default=True, nullable=False)
    run_failed_alerts: bool = Field(default=True, nullable=False)
    spend_cap_alerts: bool = Field(default=True, nullable=False)
    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
