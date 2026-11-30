import re
from uuid import UUID, uuid4

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlmodel import Session, select

from app.auth import WorkspaceContext, get_workspace_context, require_role
from app.db import get_scoped_by_id, get_session, scoped_select
from app.model_router import AllModelsFailedError, call_model_json
from app.models import (
    Agent,
    AgentStatus,
    AgentVersion,
    AgentVersionStatus,
    Connection,
    Run,
    RunStatus,
    Template,
    WorkspaceRole,
    utc_now,
)
from app.routers.templates import sanitize_workflow_for_template, serialize_template
from app.workflow_schema import (
    WorkflowDefinition,
    WorkflowStep,
    validate_workflow,
)

router = APIRouter(prefix="/agents", tags=["agents"])


class AgentProposeRequest(BaseModel):
    prompt: str


class ProposedWorkflow(BaseModel):
    name: str
    steps: list[WorkflowStep]


class AgentUpsertRequest(BaseModel):
    name: str
    description: str | None = None
    steps: list[WorkflowStep]


def _get_active_agent(
    session: Session,
    agent_id: UUID,
    workspace_id: UUID,
) -> Agent:
    agent = get_scoped_by_id(session, Agent, agent_id, workspace_id)
    if agent is None or agent.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found.",
        )
    return agent


def _get_latest_version(
    session: Session,
    agent_id: UUID,
    workspace_id: UUID,
) -> AgentVersion | None:
    versions = session.exec(
        scoped_select(AgentVersion, workspace_id)
        .where(AgentVersion.agent_id == agent_id)
        .order_by(AgentVersion.version_number.desc())
    ).all()
    return versions[0] if versions else None


def _has_mid_approval_run(
    session: Session,
    agent_id: UUID,
    workspace_id: UUID,
) -> bool:
    waiting = session.exec(
        scoped_select(Run, workspace_id).where(
            Run.agent_id == agent_id,
            Run.status == RunStatus.waiting_approval,
        )
    ).first()
    return waiting is not None


def _validate_or_raise(
    steps: list[WorkflowStep],
    role: WorkspaceRole,
) -> WorkflowDefinition:
    workflow = WorkflowDefinition(steps=steps)
    errors = validate_workflow(workflow, actor_role=role)
    if errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "Workflow validation failed.",
                "errors": [e.model_dump() for e in errors],
            },
        )
    return workflow


@router.get("")
def list_agents(
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> list[dict]:
    agents = session.exec(
        scoped_select(Agent, ctx.workspace.id).where(Agent.deleted_at.is_(None))
    ).all()
    return [
        {
            "id": str(a.id),
            "name": a.name,
            "description": a.description,
            "status": a.status.value,
            "last_run_at": None,
            "success_rate": None,
        }
        for a in agents
    ]


@router.post("/propose")
def propose_agent(
    body: AgentProposeRequest,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    prompt = body.prompt.strip()
    if not prompt:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Describe what you want the agent to do.",
        )

    propose_prompt = (
        "Design an approval-first workflow JSON with `name` and `steps`.\n"
        "Allowed step types: trigger, ai_task, tool_action, condition, human_approval, wait, end.\n"
        "Registered tools: gmail_read, sheets_read, http_get, email_send, sheets_append, http_post, payment_send.\n"
        "Rules: exactly one trigger first, finish with end, no cycles, and put human_approval immediately before any side-effect tool_action.\n"
        f"Job description: {prompt}"
    )

    try:
        proposed, _model, _tokens, _cost = call_model_json(
            session=session,
            workspace_id=ctx.workspace.id,
            task_type="propose",
            prompt=propose_prompt,
            output_model=ProposedWorkflow,
        )
    except AllModelsFailedError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    _validate_or_raise(proposed.steps, ctx.role)
    return proposed.model_dump(mode="json")


@router.post("", status_code=status.HTTP_201_CREATED)
def create_agent(
    body: AgentUpsertRequest,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    name = body.name.strip()
    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Agent name is required.",
        )

    workflow = _validate_or_raise(body.steps, ctx.role)

    agent = Agent(
        workspace_id=ctx.workspace.id,
        name=name,
        description=body.description,
        status=AgentStatus.draft,
    )
    session.add(agent)
    session.flush()

    version = AgentVersion(
        workspace_id=ctx.workspace.id,
        agent_id=agent.id,
        version_number=1,
        status=AgentVersionStatus.draft,
        workflow_json=workflow.model_dump(mode="json"),
    )
    session.add(version)
    session.commit()
    session.refresh(agent)

    return {
        "id": str(agent.id),
        "name": agent.name,
        "status": agent.status.value,
    }


@router.get("/{agent_id}")
def get_agent(
    agent_id: UUID,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> dict:
    agent = _get_active_agent(session, agent_id, ctx.workspace.id)
    versions = session.exec(
        scoped_select(AgentVersion, ctx.workspace.id)
        .where(AgentVersion.agent_id == agent.id)
        .order_by(AgentVersion.version_number.desc())
    ).all()
    published = next((v for v in versions if v.status == AgentVersionStatus.published), None)
    draft = next((v for v in versions if v.status == AgentVersionStatus.draft), None)
    active_ver = draft or published or (versions[0] if versions else None)
    has_pending = _has_mid_approval_run(session, agent.id, ctx.workspace.id)

    return {
        "id": str(agent.id),
        "name": agent.name,
        "description": agent.description,
        "status": agent.status.value,
        "has_pending_approval": has_pending,
        "version_number": active_ver.version_number if active_ver else None,
        "published_version": (
            {
                "id": str(published.id),
                "version_number": published.version_number,
                "published_at": published.published_at.isoformat() if published.published_at else None,
                "steps": published.workflow_json.get("steps", []),
            }
            if published
            else None
        ),
        "draft_version": (
            {
                "id": str(draft.id),
                "version_number": draft.version_number,
                "updated_at": draft.updated_at.isoformat(),
                "steps": draft.workflow_json.get("steps", []),
            }
            if draft
            else None
        ),
        "steps": active_ver.workflow_json.get("steps", []) if active_ver else [],
    }


@router.put("/{agent_id}")
def save_draft(
    agent_id: UUID,
    body: AgentUpsertRequest,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    agent = _get_active_agent(session, agent_id, ctx.workspace.id)
    if _has_mid_approval_run(session, agent.id, ctx.workspace.id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot edit this agent while a run is waiting for approval.",
        )
    name = body.name.strip()
    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Agent name is required.",
        )

    workflow = _validate_or_raise(body.steps, ctx.role)

    agent.name = name
    agent.description = body.description
    agent.updated_at = utc_now()
    session.add(agent)

    latest = _get_latest_version(session, agent.id, ctx.workspace.id)
    if latest is not None and latest.status == AgentVersionStatus.draft:
        latest.workflow_json = workflow.model_dump(mode="json")
        latest.updated_at = utc_now()
        session.add(latest)
    else:
        next_num = (latest.version_number + 1) if latest else 1
        new_draft = AgentVersion(
            workspace_id=ctx.workspace.id,
            agent_id=agent.id,
            version_number=next_num,
            status=AgentVersionStatus.draft,
            workflow_json=workflow.model_dump(mode="json"),
        )
        session.add(new_draft)

    session.commit()
    session.refresh(agent)
    return {
        "id": str(agent.id),
        "name": agent.name,
        "status": agent.status.value,
    }


@router.post("/{agent_id}/publish")
def publish_agent(
    agent_id: UUID,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    agent = _get_active_agent(session, agent_id, ctx.workspace.id)
    latest = _get_latest_version(session, agent.id, ctx.workspace.id)
    if latest is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Agent has no workflow version to publish.",
        )

    workflow = WorkflowDefinition.model_validate(latest.workflow_json)
    _validate_or_raise(workflow.steps, ctx.role)

    if latest.status == AgentVersionStatus.draft:
        latest.status = AgentVersionStatus.published
        latest.published_at = utc_now()
        latest.updated_at = utc_now()
        session.add(latest)

    agent.status = AgentStatus.live
    agent.updated_at = utc_now()
    session.add(agent)
    session.commit()
    session.refresh(latest)

    return {
        "id": str(agent.id),
        "status": agent.status.value,
        "version_number": latest.version_number,
    }


@router.get("/{agent_id}/versions")
def list_versions(
    agent_id: UUID,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> list[dict]:
    _get_active_agent(session, agent_id, ctx.workspace.id)
    versions = session.exec(
        scoped_select(AgentVersion, ctx.workspace.id)
        .where(AgentVersion.agent_id == agent_id)
        .order_by(AgentVersion.version_number.desc())
    ).all()
    return [
        {
            "id": str(v.id),
            "version_number": v.version_number,
            "status": v.status.value,
            "created_at": v.created_at.isoformat(),
            "published_at": v.published_at.isoformat() if v.published_at else None,
            "steps": v.workflow_json.get("steps", []),
        }
        for v in versions
    ]


@router.get("/{agent_id}/versions/diff")
def diff_versions(
    agent_id: UUID,
    from_version: int = Query(...),
    to_version: int = Query(...),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> dict:
    _get_active_agent(session, agent_id, ctx.workspace.id)
    versions = session.exec(
        scoped_select(AgentVersion, ctx.workspace.id).where(
            AgentVersion.agent_id == agent_id
        )
    ).all()
    by_num = {v.version_number: v for v in versions}
    v_from = by_num.get(from_version)
    v_to = by_num.get(to_version)
    if v_from is None or v_to is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or both versions were not found.",
        )

    from_steps = {s["id"]: s for s in v_from.workflow_json.get("steps", [])}
    to_steps = {s["id"]: s for s in v_to.workflow_json.get("steps", [])}

    changes = []
    for sid, s_to in to_steps.items():
        if sid not in from_steps:
            changes.append(
                {
                    "step_id": sid,
                    "title": s_to.get("title", sid),
                    "change_type": "added",
                    "summary": f"Added {s_to.get('type')} step '{s_to.get('title', sid)}'.",
                }
            )
        elif from_steps[sid] != s_to:
            changes.append(
                {
                    "step_id": sid,
                    "title": s_to.get("title", sid),
                    "change_type": "modified",
                    "summary": f"Updated step '{s_to.get('title', sid)}'.",
                }
            )
    for sid, s_from in from_steps.items():
        if sid not in to_steps:
            changes.append(
                {
                    "step_id": sid,
                    "title": s_from.get("title", sid),
                    "change_type": "removed",
                    "summary": f"Removed {s_from.get('type')} step '{s_from.get('title', sid)}'.",
                }
            )

    return {
        "from_version": from_version,
        "to_version": to_version,
        "changes": changes,
    }


@router.post("/{agent_id}/rollback/{version_number}")
def rollback_agent_version(
    agent_id: UUID,
    version_number: int,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    agent = _get_active_agent(session, agent_id, ctx.workspace.id)
    if _has_mid_approval_run(session, agent.id, ctx.workspace.id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot roll back this agent while a run is waiting for approval.",
        )

    versions = session.exec(
        scoped_select(AgentVersion, ctx.workspace.id)
        .where(AgentVersion.agent_id == agent.id)
        .order_by(AgentVersion.version_number.desc())
    ).all()
    target = next((v for v in versions if v.version_number == version_number), None)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target version not found.",
        )

    next_num = (versions[0].version_number + 1) if versions else 1
    now = utc_now()
    rolled = AgentVersion(
        workspace_id=ctx.workspace.id,
        agent_id=agent.id,
        version_number=next_num,
        status=AgentVersionStatus.published,
        workflow_json=target.workflow_json,
        published_at=now,
    )
    session.add(rolled)
    agent.status = AgentStatus.live
    agent.updated_at = now
    session.add(agent)
    session.commit()
    session.refresh(rolled)

    return {
        "id": str(agent.id),
        "status": agent.status.value,
        "version_number": rolled.version_number,
        "rolled_back_from": version_number,
    }


@router.post("/{agent_id}/pause")
def pause_agent(
    agent_id: UUID,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    agent = _get_active_agent(session, agent_id, ctx.workspace.id)
    agent.status = AgentStatus.paused
    agent.updated_at = utc_now()
    session.add(agent)
    session.commit()
    return {"id": str(agent.id), "status": agent.status.value}


@router.post("/{agent_id}/resume")
def resume_agent(
    agent_id: UUID,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    agent = _get_active_agent(session, agent_id, ctx.workspace.id)
    agent.status = AgentStatus.live
    agent.updated_at = utc_now()
    session.add(agent)
    session.commit()
    return {"id": str(agent.id), "status": agent.status.value}


@router.post("/{agent_id}/duplicate", status_code=status.HTTP_201_CREATED)
def duplicate_agent(
    agent_id: UUID,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    source = _get_active_agent(session, agent_id, ctx.workspace.id)
    latest = _get_latest_version(session, source.id, ctx.workspace.id)

    copy_agent = Agent(
        workspace_id=ctx.workspace.id,
        name=f"{source.name} (Copy)",
        description=source.description,
        status=AgentStatus.draft,
    )
    session.add(copy_agent)
    session.flush()

    if latest is not None:
        copy_version = AgentVersion(
            workspace_id=ctx.workspace.id,
            agent_id=copy_agent.id,
            version_number=1,
            status=AgentVersionStatus.draft,
            workflow_json=latest.workflow_json,
        )
        session.add(copy_version)

    session.commit()
    session.refresh(copy_agent)
    return {
        "id": str(copy_agent.id),
        "name": copy_agent.name,
        "status": copy_agent.status.value,
    }


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def soft_delete_agent(
    agent_id: UUID,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> Response:
    agent = _get_active_agent(session, agent_id, ctx.workspace.id)
    agent.deleted_at = utc_now()
    agent.updated_at = utc_now()
    session.add(agent)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class SaveAsTemplateRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    category: str | None = None


@router.post("/{agent_id}/save-as-template", status_code=status.HTTP_201_CREATED)
def save_agent_as_template(
    agent_id: UUID,
    body: SaveAsTemplateRequest | None = Body(default=None),
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    agent = _get_active_agent(session, agent_id, ctx.workspace.id)
    latest = _get_latest_version(session, agent.id, ctx.workspace.id)
    if latest is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Agent has no workflow version to save as a template.",
        )

    connections = list(
        session.exec(
            select(Connection).where(Connection.workspace_id == ctx.workspace.id)
        ).all()
    )
    connection_ids = [str(c.id) for c in connections]

    sanitized_workflow = sanitize_workflow_for_template(
        latest.workflow_json or {},
        workspace_id=str(ctx.workspace.id),
        agent_id=str(agent.id),
        connection_ids=connection_ids,
    )

    tpl_name = (
        body.name.strip()
        if body and body.name and body.name.strip()
        else agent.name
    )
    tpl_desc = (
        body.description.strip()
        if body and body.description and body.description.strip()
        else (agent.description or f"Reusable template created from {agent.name}.")
    )
    tpl_category = (
        body.category.strip()
        if body and body.category and body.category.strip()
        else "Custom"
    )
    base_slug = re.sub(r"[^a-z0-9]+", "-", tpl_name.lower()).strip("-") or "template"
    slug = f"{base_slug}-{uuid4().hex[:8]}"

    template = Template(
        slug=slug,
        name=tpl_name,
        description=tpl_desc,
        category=tpl_category,
        workflow_json=sanitized_workflow,
    )
    session.add(template)
    session.commit()
    session.refresh(template)
    return serialize_template(template)
