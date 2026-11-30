"""Add usage_ledger table and paused_retry run status.

Revision ID: 0004_usage_ledger
Revises: 0003_runs_steps_and_jobs
Create Date: 2026-11-29 23:47:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_usage_ledger"
down_revision: Union[str, Sequence[str], None] = "0003_runs_steps_and_jobs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE runstatus ADD VALUE IF NOT EXISTS 'paused_retry'")

    op.create_table(
        "usage_ledger",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=True),
        sa.Column("agent_id", sa.Uuid(), nullable=True),
        sa.Column("task_type", sa.String(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False),
        sa.Column("completion_tokens", sa.Integer(), nullable=False),
        sa.Column("total_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_usd", sa.Float(), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("friendly_error", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["run_id"], ["runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_usage_ledger_agent_id"), "usage_ledger", ["agent_id"], unique=False
    )
    op.create_index(
        op.f("ix_usage_ledger_run_id"), "usage_ledger", ["run_id"], unique=False
    )
    op.create_index(
        op.f("ix_usage_ledger_workspace_id"),
        "usage_ledger",
        ["workspace_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_usage_ledger_workspace_id"), table_name="usage_ledger")
    op.drop_index(op.f("ix_usage_ledger_run_id"), table_name="usage_ledger")
    op.drop_index(op.f("ix_usage_ledger_agent_id"), table_name="usage_ledger")
    op.drop_table("usage_ledger")
