from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import func
from sqlmodel import Session, select

from app.models import Agent, UsageLedger, Workspace, utc_now
from app.notifications import notify_spend_cap_close


class GuardrailExceededError(RuntimeError):
    """Raised when a workspace or agent guardrail blocks a model call or run."""


def check_guardrails_before_model_call(
    session: Session,
    workspace_id: UUID,
    agent_id: UUID | None = None,
) -> None:
    """Enforce global pause, workspace/agent spend caps, and rate limits BEFORE any model call."""
    workspace = session.get(Workspace, workspace_id)
    if workspace is None:
        return

    if workspace.global_paused:
        raise GuardrailExceededError(
            "Workspace is paused. Resume runs in Usage before continuing."
        )

    now = utc_now()
    month_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)

    ws_spend = session.exec(
        select(func.coalesce(func.sum(UsageLedger.cost_usd), 0.0)).where(
            UsageLedger.workspace_id == workspace_id,
            UsageLedger.created_at >= month_start,
        )
    ).one()
    ws_spend_val = float(ws_spend or 0.0)
    if workspace.spend_cap_usd > 0 and ws_spend_val >= 0.8 * workspace.spend_cap_usd:
        notify_spend_cap_close(
            session,
            workspace_id,
            scope="workspace",
            spend_usd=ws_spend_val,
            cap_usd=workspace.spend_cap_usd,
        )
    if ws_spend_val >= workspace.spend_cap_usd:
        raise GuardrailExceededError(
            f"Workspace monthly spend cap (${workspace.spend_cap_usd:.2f}) reached."
        )

    if agent_id is not None:
        agent = session.get(Agent, agent_id)
        if agent is not None and agent.spend_cap_usd is not None:
            agent_spend = session.exec(
                select(func.coalesce(func.sum(UsageLedger.cost_usd), 0.0)).where(
                    UsageLedger.workspace_id == workspace_id,
                    UsageLedger.agent_id == agent_id,
                    UsageLedger.created_at >= month_start,
                )
            ).one()
            agent_spend_val = float(agent_spend or 0.0)
            if agent.spend_cap_usd > 0 and agent_spend_val >= 0.8 * agent.spend_cap_usd:
                notify_spend_cap_close(
                    session,
                    workspace_id,
                    scope="agent",
                    spend_usd=agent_spend_val,
                    cap_usd=agent.spend_cap_usd,
                )
            if agent_spend_val >= agent.spend_cap_usd:
                raise GuardrailExceededError(
                    f"Agent spend cap (${agent.spend_cap_usd:.2f}) reached."
                )

    one_min_ago = now - timedelta(minutes=1)
    recent_calls = session.exec(
        select(func.count(UsageLedger.id)).where(
            UsageLedger.workspace_id == workspace_id,
            UsageLedger.created_at >= one_min_ago,
        )
    ).one()
    if int(recent_calls or 0) >= workspace.rate_limit_per_minute:
        raise GuardrailExceededError(
            f"Workspace rate limit ({workspace.rate_limit_per_minute} calls/min) exceeded."
        )
