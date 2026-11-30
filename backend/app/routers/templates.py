import re
from copy import deepcopy
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app.auth import WorkspaceContext, get_workspace_context, require_role
from app.db import get_session
from app.models import (
    Agent,
    AgentStatus,
    AgentVersion,
    AgentVersionStatus,
    Template,
    WorkspaceRole,
)
from app.tools_registry import TOOL_REGISTRY, ToolRiskLevel

router = APIRouter(prefix="/templates", tags=["templates"])

STARTER_TEMPLATES = [
    {
        "slug": "hiring-screener",
        "name": "Hiring screener",
        "description": "Reads CV emails, scores against a job description, asks HR to approve, and sends the next-stage email.",
        "category": "HR",
        "workflow_json": {
            "steps": [
                {"id": "s1", "type": "trigger", "title": "New CV email arrives", "trigger_type": "gmail"},
                {"id": "s2", "type": "ai_task", "title": "Extract CV & score candidate", "instructions": "Extract candidate details and score against the job description."},
                {"id": "s3", "type": "human_approval", "title": "HR approval"},
                {"id": "s4", "type": "tool_action", "title": "Send next-stage email", "tool_name": "send_email"},
                {"id": "s5", "type": "end", "title": "Finish"},
            ]
        },
    },
    {
        "slug": "invoice-checker",
        "name": "Invoice checker",
        "description": "Reads invoice emails, extracts fields, flags mismatches for finance approval, and logs to Google Sheets.",
        "category": "Finance",
        "workflow_json": {
            "steps": [
                {"id": "s1", "type": "trigger", "title": "New invoice email", "trigger_type": "gmail"},
                {"id": "s2", "type": "ai_task", "title": "Extract invoice fields", "instructions": "Extract vendor, invoice number, and total amount."},
                {"id": "s3", "type": "human_approval", "title": "Finance approval"},
                {"id": "s4", "type": "tool_action", "title": "Append to Google Sheets", "tool_name": "sheets_append"},
                {"id": "s5", "type": "end", "title": "Finish"},
            ]
        },
    },
    {
        "slug": "support-triage",
        "name": "Support triage",
        "description": "Reads support tickets, classifies urgency, drafts replies for human review, and sends approved responses.",
        "category": "Support",
        "workflow_json": {
            "steps": [
                {"id": "s1", "type": "trigger", "title": "New support email", "trigger_type": "gmail"},
                {"id": "s2", "type": "ai_task", "title": "Classify and draft reply", "instructions": "Classify urgency and draft a helpful reply."},
                {"id": "s3", "type": "human_approval", "title": "Support lead approval"},
                {"id": "s4", "type": "tool_action", "title": "Send reply", "tool_name": "send_email"},
                {"id": "s5", "type": "end", "title": "Finish"},
            ]
        },
    },
]


_SECRET_KEY_PATTERN = re.compile(
    r"(secret|api[_-]?key|token|password|authorization|private[_-]?key|signing[_-]?secret|bearer|credential)",
    re.IGNORECASE,
)
_CONNECTION_KEY_NAMES = {"connection_id", "connection_ids"}
_WORKSPACE_KEY_NAMES = {"workspace_id", "agent_id", "trigger_id", "created_by", "user_id"}
_PLACEHOLDER_CONFIG_KEYS = {"spreadsheet_id": "{{SPREADSHEET_ID}}"}
_SECRET_VALUE_PATTERNS = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._\-+/=]{8,}", re.IGNORECASE), r"\1{{SECRET_TOKEN}}"),
    (re.compile(r"\b(sk-[A-Za-z0-9\-_]{10,}|ghp_[A-Za-z0-9]{10,}|AIza[A-Za-z0-9\-_]{10,}|whsec_[A-Za-z0-9\-_]{10,})"), "{{SECRET_TOKEN}}"),
    (re.compile(r"([?&](?:token|key|secret|password|api_key)=)[^&\s]+", re.IGNORECASE), r"\1{{SECRET_TOKEN}}"),
]
_PLACEHOLDER_TOKEN_PATTERN = re.compile(r"\{\{([A-Z0-9_]+)\}\}")

_TOOL_CONNECTION_MAP = {
    "gmail_read": "gmail",
    "send_email": "gmail",
    "email_send": "gmail",
    "sheets_read": "google_sheets",
    "sheets_append": "google_sheets",
    "http_request": "http_webhook",
    "http_post": "http_webhook",
}


def _collect_key_values(value: Any, target_key: str, out: list[str]) -> None:
    if isinstance(value, dict):
        for k, v in value.items():
            if str(k).lower() == target_key and isinstance(v, str) and v:
                out.append(v)
            else:
                _collect_key_values(v, target_key, out)
    elif isinstance(value, list):
        for item in value:
            _collect_key_values(item, target_key, out)


def _sanitize_string(
    value: str,
    *,
    workspace_id: str | None = None,
    agent_id: str | None = None,
    connection_ids: list[str] | None = None,
    spreadsheet_ids: list[str] | None = None,
) -> str:
    result = value
    if workspace_id:
        result = result.replace(workspace_id, "{{WORKSPACE_ID}}")
    if agent_id:
        result = result.replace(agent_id, "{{AGENT_ID}}")
    for conn_id in connection_ids or []:
        if conn_id:
            result = result.replace(conn_id, "{{CONNECTION_ID}}")
    for sheet_id in spreadsheet_ids or []:
        if sheet_id:
            result = result.replace(sheet_id, "{{SPREADSHEET_ID}}")
    for pattern, replacement in _SECRET_VALUE_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


def _sanitize_value(
    value: Any,
    *,
    workspace_id: str | None = None,
    agent_id: str | None = None,
    connection_ids: list[str] | None = None,
    spreadsheet_ids: list[str] | None = None,
) -> Any:
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            key_lower = str(k).lower()
            if key_lower in _WORKSPACE_KEY_NAMES:
                continue
            if key_lower == "connection_id":
                cleaned[k] = "{{CONNECTION_ID}}"
                continue
            if key_lower == "connection_ids":
                cleaned[k] = ["{{CONNECTION_ID}}"]
                continue
            if key_lower in _PLACEHOLDER_CONFIG_KEYS:
                cleaned[k] = _PLACEHOLDER_CONFIG_KEYS[key_lower]
                continue
            if _SECRET_KEY_PATTERN.search(key_lower):
                normalized = re.sub(r"[^A-Z0-9]+", "_", str(k).upper()).strip("_") or "SECRET"
                cleaned[k] = f"{{{{SECRET_{normalized}}}}}"
                continue
            cleaned[k] = _sanitize_value(
                v,
                workspace_id=workspace_id,
                agent_id=agent_id,
                connection_ids=connection_ids,
                spreadsheet_ids=spreadsheet_ids,
            )
        return cleaned
    if isinstance(value, list):
        return [
            _sanitize_value(
                item,
                workspace_id=workspace_id,
                agent_id=agent_id,
                connection_ids=connection_ids,
                spreadsheet_ids=spreadsheet_ids,
            )
            for item in value
        ]
    if isinstance(value, str):
        return _sanitize_string(
            value,
            workspace_id=workspace_id,
            agent_id=agent_id,
            connection_ids=connection_ids,
            spreadsheet_ids=spreadsheet_ids,
        )
    return value


def sanitize_workflow_for_template(
    workflow_json: dict[str, Any],
    *,
    workspace_id: str | None = None,
    agent_id: str | None = None,
    connection_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Strip workspace identifiers, connection IDs, and secrets into placeholders."""
    spreadsheet_ids: list[str] = []
    _collect_key_values(workflow_json, "spreadsheet_id", spreadsheet_ids)
    return _sanitize_value(
        deepcopy(workflow_json),
        workspace_id=workspace_id,
        agent_id=agent_id,
        connection_ids=connection_ids,
        spreadsheet_ids=spreadsheet_ids,
    )


def _collect_placeholders(value: Any, step_id: str | None, seen: dict[str, dict]) -> None:
    if isinstance(value, dict):
        current_step = value.get("id") if isinstance(value.get("id"), str) and "type" in value else step_id
        for v in value.values():
            _collect_placeholders(v, current_step, seen)
    elif isinstance(value, list):
        for item in value:
            _collect_placeholders(item, step_id, seen)
    elif isinstance(value, str):
        for match in _PLACEHOLDER_TOKEN_PATTERN.findall(value):
            if match not in seen:
                seen[match] = {
                    "key": match,
                    "label": match.replace("_", " ").title(),
                    "step_id": step_id,
                }


def inspect_template_metadata(workflow_json: dict[str, Any]) -> dict[str, Any]:
    """Compute required connections, overall risk level, and placeholders for a template."""
    steps = workflow_json.get("steps", [])
    required_connections: list[str] = []
    highest_risk = "low"
    risk_rank = {"low": 0, "medium": 1, "high": 2}

    for step in steps:
        if not isinstance(step, dict):
            continue
        if step.get("type") == "trigger" and step.get("trigger_type") == "gmail":
            if "gmail" not in required_connections:
                required_connections.append("gmail")
        if step.get("type") == "tool_action":
            tool_name = str(step.get("tool_name") or "")
            conn = _TOOL_CONNECTION_MAP.get(tool_name)
            if conn and conn not in required_connections:
                required_connections.append(conn)
            tool = TOOL_REGISTRY.get(tool_name)
            if tool is not None:
                step_risk = (
                    "high"
                    if tool.risk_level == ToolRiskLevel.external
                    else "medium"
                    if tool.risk_level == ToolRiskLevel.write
                    else "low"
                )
                if risk_rank[step_risk] > risk_rank[highest_risk]:
                    highest_risk = step_risk

    seen_placeholders: dict[str, dict] = {}
    _collect_placeholders(workflow_json, None, seen_placeholders)

    return {
        "required_connections": required_connections,
        "risk_level": highest_risk,
        "placeholders": list(seen_placeholders.values()),
    }


def serialize_template(t: Template) -> dict[str, Any]:
    meta = inspect_template_metadata(t.workflow_json or {})
    return {
        "id": str(t.id),
        "slug": t.slug,
        "name": t.name,
        "description": t.description,
        "category": t.category,
        "required_connections": meta["required_connections"],
        "risk_level": meta["risk_level"],
        "placeholders": meta["placeholders"],
        "steps": [
            {
                "id": s.get("id"),
                "type": s.get("type"),
                "title": s.get("title"),
                "description": s.get("instructions", ""),
                "tool_name": s.get("tool_name"),
                "requires_approval": s.get("type") == "human_approval",
            }
            for s in (t.workflow_json or {}).get("steps", [])
        ],
    }


def _apply_placeholders(value: Any, values: dict[str, str]) -> Any:
    if isinstance(value, dict):
        return {k: _apply_placeholders(v, values) for k, v in value.items()}
    if isinstance(value, list):
        return [_apply_placeholders(item, values) for item in value]
    if isinstance(value, str):
        result = value
        for k, v in values.items():
            result = result.replace(f"{{{{{k}}}}}", v)
        return result
    return value


class UseTemplateRequest(BaseModel):
    name: str | None = None
    placeholder_values: dict[str, str] = Field(default_factory=dict)


def _ensure_templates(session: Session) -> list[Template]:
    existing = list(session.exec(select(Template)).all())
    by_slug = {t.slug: t for t in existing}
    created = False
    for tpl in STARTER_TEMPLATES:
        if tpl["slug"] not in by_slug:
            session.add(Template(**tpl))
            created = True
    if created:
        session.commit()
        existing = list(session.exec(select(Template)).all())
    return existing


@router.get("")
def list_templates(
    _ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> list[dict]:
    templates = _ensure_templates(session)
    return [serialize_template(t) for t in templates]


@router.post("/{template_id}/use", status_code=status.HTTP_201_CREATED)
def use_template(
    template_id: UUID,
    body: UseTemplateRequest | None = Body(default=None),
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    template = session.get(Template, template_id)
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found.")

    workflow_json = deepcopy(template.workflow_json)
    if body and body.placeholder_values:
        workflow_json = _apply_placeholders(workflow_json, body.placeholder_values)

    agent_name = (body.name.strip() if body and body.name and body.name.strip() else template.name)
    agent = Agent(
        workspace_id=ctx.workspace.id,
        name=agent_name,
        description=template.description,
        status=AgentStatus.draft,
    )
    session.add(agent)
    session.flush()

    version = AgentVersion(
        workspace_id=ctx.workspace.id,
        agent_id=agent.id,
        version_number=1,
        status=AgentVersionStatus.draft,
        workflow_json=workflow_json,
    )
    session.add(version)
    session.commit()
    session.refresh(agent)

    return {
        "id": str(agent.id),
        "name": agent.name,
        "status": agent.status.value,
    }
