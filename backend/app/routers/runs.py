import json
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from langgraph.checkpoint.memory import MemorySaver
from pydantic import BaseModel
from sqlmodel import Session

from app.auth import WorkspaceContext, get_workspace_context, require_role
from app.db import get_scoped_by_id, get_session, scoped_select
from app.models import (
    Agent,
    AgentStatus,
    AgentVersion,
    AgentVersionStatus,
    Job,
    JobStatus,
    Run,
    RunStatus,
    RunStep,
    WorkspaceRole,
    utc_now,
)
from app.runtime.graph import compile_workflow_graph
from app.workflow_schema import WorkflowDefinition, WorkflowStep, validate_workflow

router = APIRouter(prefix="/runs", tags=["runs"])


class CreateRunRequest(BaseModel):
    agent_id: UUID
    input_payload: dict = {}
    idempotency_key: str | None = None
    max_steps: int = 25
    timeout_seconds: int = 300


class TestRunRequest(BaseModel):
    agent_id: UUID | None = None
    steps: list[WorkflowStep]
    sample_input: str = ""


def _map_status_for_ui(run_status: RunStatus) -> str:
    if run_status in (RunStatus.queued, RunStatus.running):
        return "running"
    if run_status == RunStatus.waiting_approval:
        return "waiting_approval"
    if run_status == RunStatus.succeeded:
        return "succeeded"
    return "failed"


def _parse_iso_bound(raw: str, *, end_of_day: bool = False) -> datetime:
    text = raw.strip()
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        dt = datetime.fromisoformat(text).replace(tzinfo=timezone.utc)
        if end_of_day:
            dt = dt.replace(hour=23, minute=59, second=59, microsecond=999999)
        return dt
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@router.get("")
def list_runs(
    agent_id: UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    q: str | None = Query(default=None),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> list[dict]:
    stmt = scoped_select(Run, ctx.workspace.id)
    if agent_id is not None:
        stmt = stmt.where(Run.agent_id == agent_id)
    runs = list(session.exec(stmt.order_by(Run.created_at.desc())).all())
    agents = {
        a.id: a.name
        for a in session.exec(scoped_select(Agent, ctx.workspace.id)).all()
    }

    from_dt = _parse_iso_bound(date_from, end_of_day=False) if date_from else None
    to_dt = _parse_iso_bound(date_to, end_of_day=True) if date_to else None
    needle = q.strip().lower() if q and q.strip() else None

    matching_run_ids_by_step: set[UUID] | None = None
    if needle is not None:
        all_steps = session.exec(scoped_select(RunStep, ctx.workspace.id)).all()
        matching_run_ids_by_step = set()
        for step in all_steps:
            blob = json.dumps(
                {
                    "title": step.title,
                    "outputs": step.outputs,
                    "tool_calls": step.tool_calls,
                    "error": step.error_message,
                },
                default=str,
            ).lower()
            if needle in blob:
                matching_run_ids_by_step.add(step.run_id)

    filtered: list[dict] = []
    for r in runs:
        ui_status = _map_status_for_ui(r.status)
        if status_filter and status_filter != "all":
            if status_filter not in (ui_status, r.status.value):
                continue

        created_utc = _as_utc(r.created_at)
        if from_dt is not None and created_utc < from_dt:
            continue
        if to_dt is not None and created_utc > to_dt:
            continue

        agent_name = agents.get(r.agent_id, "Agent")
        if needle is not None:
            in_steps = matching_run_ids_by_step is not None and r.id in matching_run_ids_by_step
            in_run = needle in agent_name.lower() or (
                r.error_message is not None and needle in r.error_message.lower()
            )
            if not in_steps and not in_run:
                continue

        payload = r.input_payload or {}
        filtered.append(
            {
                "id": str(r.id),
                "agent_id": str(r.agent_id),
                "agent_name": agent_name,
                "status": ui_status,
                "raw_status": r.status.value,
                "dry_run": bool(payload.get("__dry_run")),
                "error_message": r.error_message,
                "cost_usd": r.cost_usd,
                "created_at": r.created_at.isoformat(),
            }
        )
    return filtered


@router.post("", status_code=status.HTTP_201_CREATED)
def start_run(
    body: CreateRunRequest,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    agent = get_scoped_by_id(session, Agent, body.agent_id, ctx.workspace.id)
    if agent is None or agent.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found.",
        )
    if agent.status == AgentStatus.paused:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Agent is paused.",
        )

    # Idempotency check: same event never starts the same run twice
    if body.idempotency_key:
        existing = session.exec(
            scoped_select(Run, ctx.workspace.id).where(
                Run.agent_id == agent.id,
                Run.idempotency_key == body.idempotency_key,
            )
        ).first()
        if existing is not None:
            return {
                "id": str(existing.id),
                "status": _map_status_for_ui(existing.status),
                "deduplicated": True,
            }

    published_versions = session.exec(
        scoped_select(AgentVersion, ctx.workspace.id)
        .where(
            AgentVersion.agent_id == agent.id,
            AgentVersion.status == AgentVersionStatus.published,
        )
        .order_by(AgentVersion.version_number.desc())
    ).all()
    if not published_versions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Publish the agent before starting a production run.",
        )
    version = published_versions[0]

    run = Run(
        workspace_id=ctx.workspace.id,
        agent_id=agent.id,
        agent_version_id=version.id,
        status=RunStatus.queued,
        idempotency_key=body.idempotency_key,
        input_payload=body.input_payload,
        max_steps=body.max_steps,
        timeout_seconds=body.timeout_seconds,
    )
    session.add(run)
    session.flush()

    job = Job(
        workspace_id=ctx.workspace.id,
        run_id=run.id,
        status=JobStatus.queued,
    )
    session.add(job)
    session.commit()
    session.refresh(run)

    return {
        "id": str(run.id),
        "status": _map_status_for_ui(run.status),
        "deduplicated": False,
    }


@router.post("/test")
def run_test(
    body: TestRunRequest,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
) -> dict:
    workflow = WorkflowDefinition(steps=body.steps)
    errors = validate_workflow(workflow, actor_role=ctx.role)
    if errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "Workflow validation failed.",
                "errors": [e.model_dump() for e in errors],
            },
        )

    try:
        parsed_input = json.loads(body.sample_input) if body.sample_input.strip() else {}
        if not isinstance(parsed_input, dict):
            parsed_input = {"text": body.sample_input}
    except json.JSONDecodeError:
        parsed_input = {"text": body.sample_input}

    results = []
    for step in workflow.steps:
        results.append(
            {
                "step_id": step.id,
                "title": step.title,
                "status": "waiting_approval"
                if step.type == "human_approval"
                else "succeeded",
                "output": json.dumps(parsed_input) if step.type == "trigger" else None,
                "error": None,
            }
        )
    return {"steps": results}


@router.get("/{run_id}")
def get_run_detail(
    run_id: UUID,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> dict:
    run = get_scoped_by_id(session, Run, run_id, ctx.workspace.id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found.",
        )
    agent = get_scoped_by_id(session, Agent, run.agent_id, ctx.workspace.id)
    steps = session.exec(
        scoped_select(RunStep, ctx.workspace.id)
        .where(RunStep.run_id == run.id)
        .order_by(RunStep.step_index.asc())
    ).all()

    payload = run.input_payload or {}
    return {
        "id": str(run.id),
        "agent_name": agent.name if agent else "Agent",
        "status": _map_status_for_ui(run.status),
        "raw_status": run.status.value,
        "dry_run": bool(payload.get("__dry_run")),
        "replayed_from": payload.get("__replayed_from"),
        "approval_id": None,
        "cost_usd": run.cost_usd,
        "created_at": run.created_at.isoformat(),
        "steps": [
            {
                "id": str(s.id),
                "step_index": s.step_index,
                "title": s.title,
                "step_type": s.step_type,
                "status": _map_status_for_ui(s.status),
                "inputs": s.inputs,
                "outputs": s.outputs,
                "tool_calls": s.tool_calls,
                "model_used": s.model_used,
                "tokens_total": s.tokens_total,
                "cost_usd": s.cost_usd,
                "latency_ms": s.latency_ms,
                "error_message": s.error_message,
            }
            for s in steps
        ],
    }


@router.post("/{run_id}/retry")
def retry_run(
    run_id: UUID,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    run = get_scoped_by_id(session, Run, run_id, ctx.workspace.id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found.",
        )

    run.status = RunStatus.queued
    run.error_message = None
    run.updated_at = utc_now()
    session.add(run)

    job = Job(
        workspace_id=ctx.workspace.id,
        run_id=run.id,
        status=JobStatus.queued,
    )
    session.add(job)
    session.commit()
    return {"id": str(run.id), "status": "running"}


@router.post("/{run_id}/steps/{step_id}/retry")
def retry_run_step(
    run_id: UUID,
    step_id: UUID,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    step = get_scoped_by_id(session, RunStep, step_id, ctx.workspace.id)
    if step is None or step.run_id != run_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run step not found.",
        )
    return retry_run(run_id=run_id, ctx=ctx, session=session)


@router.post("/{run_id}/cancel")
def cancel_run(
    run_id: UUID,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    run = get_scoped_by_id(session, Run, run_id, ctx.workspace.id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found.",
        )
    now = utc_now()
    run.status = RunStatus.cancelled
    run.cancelled_at = now
    run.updated_at = now
    session.add(run)

    queued_jobs = session.exec(
        scoped_select(Job, ctx.workspace.id).where(
            Job.run_id == run.id,
            Job.status == JobStatus.queued,
        )
    ).all()
    for job in queued_jobs:
        job.status = JobStatus.cancelled
        job.updated_at = now
        session.add(job)

    session.commit()
    return {"id": str(run.id), "status": "cancelled"}


class ReplayRunRequest(BaseModel):
    dry_run: bool = True


@router.post("/{run_id}/replay", status_code=status.HTTP_201_CREATED)
def replay_run(
    run_id: UUID,
    body: ReplayRunRequest | None = Body(default=None),
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    source = get_scoped_by_id(session, Run, run_id, ctx.workspace.id)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found.",
        )
    if source.status in (RunStatus.queued, RunStatus.running, RunStatus.waiting_approval):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only finished runs can be replayed.",
        )

    dry_run = body.dry_run if body is not None else True
    replay_payload = dict(source.input_payload or {})
    replay_payload["__dry_run"] = dry_run
    replay_payload["__replayed_from"] = str(source.id)

    replay = Run(
        workspace_id=ctx.workspace.id,
        agent_id=source.agent_id,
        agent_version_id=source.agent_version_id,
        status=RunStatus.queued,
        input_payload=replay_payload,
        max_steps=source.max_steps,
        timeout_seconds=source.timeout_seconds,
    )
    session.add(replay)
    session.flush()

    job = Job(
        workspace_id=ctx.workspace.id,
        run_id=replay.id,
        status=JobStatus.queued,
    )
    session.add(job)
    session.commit()
    session.refresh(replay)
    return {
        "id": str(replay.id),
        "status": _map_status_for_ui(replay.status),
        "dry_run": dry_run,
        "replayed_from": str(source.id),
    }
