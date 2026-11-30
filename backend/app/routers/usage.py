from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlmodel import Session

from app.auth import WorkspaceContext, get_workspace_context, require_role
from app.db import get_session, scoped_select
from app.models import (
    Agent,
    Job,
    JobStatus,
    Run,
    RunStatus,
    UsageLedger,
    WorkspaceRole,
    utc_now,
)

router = APIRouter(prefix="/usage", tags=["usage"])


class PauseRequest(BaseModel):
    paused: bool


class UpdateLimitsRequest(BaseModel):
    spend_cap_usd: float = Field(gt=0)
    max_steps_per_run: int = Field(ge=1)
    rate_limit_per_minute: int | None = Field(default=None, ge=1)


@router.get("")
def get_usage(
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> dict:
    ws = ctx.workspace
    rows = session.exec(scoped_select(UsageLedger, ws.id)).all()
    agents_list = [
        a
        for a in session.exec(scoped_select(Agent, ws.id)).all()
        if a.deleted_at is None
    ]
    agents = {a.id: a.name for a in agents_list}
    runs = session.exec(scoped_select(Run, ws.id)).all()

    month_spend = 0.0
    month_tokens = 0
    by_agent: dict[str, dict] = defaultdict(
        lambda: {
            "agent_id": None,
            "spend_usd": 0.0,
            "tokens": 0,
            "total_runs": 0,
            "succeeded_runs": 0,
            "failed_runs": 0,
            "success_rate": None,
        }
    )
    for agent in agents_list:
        by_agent[agent.name]["agent_id"] = str(agent.id)

    by_model: dict[str, dict] = defaultdict(lambda: {"spend_usd": 0.0, "tokens": 0})

    for row in rows:
        month_spend += float(row.cost_usd or 0.0)
        month_tokens += int(row.total_tokens or 0)
        agent_label = (
            agents.get(row.agent_id, "Workspace") if row.agent_id else "Builder / Workspace"
        )
        if row.agent_id and by_agent[agent_label]["agent_id"] is None:
            by_agent[agent_label]["agent_id"] = str(row.agent_id)
        by_agent[agent_label]["spend_usd"] += float(row.cost_usd or 0.0)
        by_agent[agent_label]["tokens"] += int(row.total_tokens or 0)
        by_model[row.model]["spend_usd"] += float(row.cost_usd or 0.0)
        by_model[row.model]["tokens"] += int(row.total_tokens or 0)

    for r in runs:
        agent_label = agents.get(r.agent_id, "Workspace")
        if by_agent[agent_label]["agent_id"] is None:
            by_agent[agent_label]["agent_id"] = str(r.agent_id)
        by_agent[agent_label]["total_runs"] += 1
        if r.status == RunStatus.succeeded:
            by_agent[agent_label]["succeeded_runs"] += 1
        elif r.status in (RunStatus.failed, RunStatus.dead_letter, RunStatus.cancelled):
            by_agent[agent_label]["failed_runs"] += 1

    for stats in by_agent.values():
        finished = stats["succeeded_runs"] + stats["failed_runs"]
        if finished > 0:
            stats["success_rate"] = round((stats["succeeded_runs"] / finished) * 100.0, 1)
        stats["spend_usd"] = round(stats["spend_usd"], 6)

    return {
        "global_paused": ws.global_paused,
        "month_spend_usd": round(month_spend, 6),
        "spend_cap_usd": ws.spend_cap_usd,
        "month_tokens": month_tokens,
        "max_steps_per_run": ws.max_steps_per_run,
        "rate_limit_per_minute": ws.rate_limit_per_minute,
        "by_agent": [{"name": k, **v} for k, v in by_agent.items()],
        "by_model": [{"name": k, **v} for k, v in by_model.items()],
    }


@router.post("/pause")
def toggle_global_pause(
    body: PauseRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.owner)),
    session: Session = Depends(get_session),
) -> dict:
    ws = ctx.workspace
    ws.global_paused = body.paused
    ws.updated_at = utc_now()
    session.add(ws)
    session.commit()
    return {"global_paused": ws.global_paused}


@router.post("/kill")
def kill_all_running_jobs(
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.owner)),
    session: Session = Depends(get_session),
) -> dict:
    """Kill switch: pause workspace and cancel all queued and running jobs/runs."""
    now = utc_now()
    ws = ctx.workspace
    ws.global_paused = True
    ws.updated_at = now
    session.add(ws)

    active_runs = session.exec(
        scoped_select(Run, ws.id).where(
            Run.status.in_([RunStatus.queued, RunStatus.running])
        )
    ).all()
    for run in active_runs:
        run.status = RunStatus.cancelled
        run.cancelled_at = now
        run.error_message = "Stopped by workspace kill switch."
        run.updated_at = now
        session.add(run)

    active_jobs = session.exec(
        scoped_select(Job, ws.id).where(
            Job.status.in_([JobStatus.queued, JobStatus.running])
        )
    ).all()
    for job in active_jobs:
        job.status = JobStatus.cancelled
        job.lease_expires_at = None
        job.updated_at = now
        session.add(job)

    session.commit()
    return {
        "global_paused": True,
        "cancelled_runs": len(active_runs),
        "cancelled_jobs": len(active_jobs),
    }


@router.put("/limits")
def update_limits(
    body: UpdateLimitsRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.owner)),
    session: Session = Depends(get_session),
) -> dict:
    ws = ctx.workspace
    ws.spend_cap_usd = body.spend_cap_usd
    ws.max_steps_per_run = body.max_steps_per_run
    if body.rate_limit_per_minute is not None:
        ws.rate_limit_per_minute = body.rate_limit_per_minute
    ws.updated_at = utc_now()
    session.add(ws)
    session.commit()
    return {
        "spend_cap_usd": ws.spend_cap_usd,
        "max_steps_per_run": ws.max_steps_per_run,
        "rate_limit_per_minute": ws.rate_limit_per_minute,
    }
