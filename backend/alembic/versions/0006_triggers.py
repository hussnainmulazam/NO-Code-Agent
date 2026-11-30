"""Add triggers and trigger_events tables.

Revision ID: 0006_triggers
Revises: 0005_connections
Create Date: 2026-11-29 23:52:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006_triggers"
down_revision: Union[str, Sequence[str], None] = "0005_connections"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    trigger_type_enum = sa.Enum(
        "manual", "schedule", "webhook", "gmail", name="triggertype"
    )
    op.create_table(
        "triggers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("trigger_type", trigger_type_enum, nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("cron_expression", sa.String(), nullable=True),
        sa.Column("encrypted_webhook_secret", sa.String(), nullable=True),
        sa.Column("gmail_label", sa.String(), nullable=True),
        sa.Column("gmail_last_history_id", sa.String(), nullable=True),
        sa.Column("last_error", sa.String(), nullable=True),
        sa.Column("last_failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_triggers_agent_id"), "triggers", ["agent_id"], unique=False)
    op.create_index(
        op.f("ix_triggers_workspace_id"), "triggers", ["workspace_id"], unique=False
    )

    op.create_table(
        "trigger_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("trigger_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.String(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("error_message", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["trigger_id"], ["triggers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("trigger_id", "event_id", name="uq_trigger_event_dedupe"),
    )
    op.create_index(
        op.f("ix_trigger_events_run_id"), "trigger_events", ["run_id"], unique=False
    )
    op.create_index(
        op.f("ix_trigger_events_trigger_id"),
        "trigger_events",
        ["trigger_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_trigger_events_workspace_id"),
        "trigger_events",
        ["workspace_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_trigger_events_workspace_id"), table_name="trigger_events")
    op.drop_index(op.f("ix_trigger_events_trigger_id"), table_name="trigger_events")
    op.drop_index(op.f("ix_trigger_events_run_id"), table_name="trigger_events")
    op.drop_table("trigger_events")
    op.drop_index(op.f("ix_triggers_workspace_id"), table_name="triggers")
    op.drop_index(op.f("ix_triggers_agent_id"), table_name="triggers")
    op.drop_table("triggers")
    sa.Enum(name="triggertype").drop(op.get_bind(), checkfirst=True)
