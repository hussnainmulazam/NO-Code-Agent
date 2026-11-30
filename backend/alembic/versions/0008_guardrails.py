"""Add guardrail columns to workspaces and agents.

Revision ID: 0008_guardrails
Revises: 0007_approvals_and_audit_log
Create Date: 2026-11-29 23:57:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008_guardrails"
down_revision: Union[str, Sequence[str], None] = "0007_approvals_and_audit_log"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "workspaces",
        sa.Column("spend_cap_usd", sa.Float(), nullable=False, server_default="25.0"),
    )
    op.add_column(
        "workspaces",
        sa.Column("max_steps_per_run", sa.Integer(), nullable=False, server_default="25"),
    )
    op.add_column(
        "workspaces",
        sa.Column(
            "rate_limit_per_minute", sa.Integer(), nullable=False, server_default="60"
        ),
    )
    op.add_column(
        "workspaces",
        sa.Column("global_paused", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(
        "agents",
        sa.Column("spend_cap_usd", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("agents", "spend_cap_usd")
    op.drop_column("workspaces", "global_paused")
    op.drop_column("workspaces", "rate_limit_per_minute")
    op.drop_column("workspaces", "max_steps_per_run")
    op.drop_column("workspaces", "spend_cap_usd")
