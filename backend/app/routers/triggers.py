import hashlib
import hmac
import json
import secrets
from datetime import datetime, timezone
from typing import Any, Callable
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.auth import WorkspaceContext, get_workspace_context, require_role
from app.crypto import decrypt_secret, encrypt_secret
from app.db import get_scoped_by_id, get_session, scoped_select
from app.models import (
    Agent,
    AgentVersion,
    AgentVersionStatus,
    Job,
    JobStatus,
    Run,
    RunStatus,
    Trigger,
    TriggerEvent,
    TriggerType,
    WorkspaceRole,
    utc_now,
)

router = APIRouter(prefix="/triggers", tags=["triggers"])

REPLAY_WINDOW_SECONDS = 300


class TriggerCreateRequest(BaseModel):
    agent_id: UUID
    trigger_type: TriggerType
    cron_expression: str | None = None
    gmail_label: str | None = None
    gmail_last_history_id: str | None = None


class ManualFireRequest(BaseModel):
    event_id: str | None = None
    payload: dict[str, Any] = {}


def _record_trigger_failure(session: Session, trigger: Trigger, error_msg: str) -> None:
    now = utc_now()
    trigger.last_error = error_msg
    trigger.last_failed_at = now
    trigger.updated_at = now
    session.add(trigger)
    session.commit()


def enqueue_trigger_run(
    session: Session,
    trigger: Trigger,
    event_id: str,
    payload: dict[str, Any],
) -> tuple[Run | None, bool]:
    """Create a TriggerEvent (deduped by trigger_id + event_id), Run, and Job."""
    existing_evt = session.exec(
        select(TriggerEvent).where(
            TriggerEvent.trigger_id == trigger.id,
            TriggerEvent.event_id == event_id,
        )
    ).first()
    if existing_evt is not None:
        existing_run = session.get(Run, existing_evt.run_id) if existing_evt.run_id else None
        return existing_run, True

    versions = session.exec(
        scoped_select(AgentVersion, trigger.workspace_id)
        .where(
            AgentVersion.agent_id == trigger.agent_id,
            AgentVersion.status == AgentVersionStatus.published,
        )
        .order_by(AgentVersion.version_number.desc())
    ).all()
    if not versions:
        msg = "Agent must be published before triggers can start runs."
        _record_trigger_failure(session, trigger, msg)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)

    version = versions[0]
    run = Run(
        workspace_id=trigger.workspace_id,
        agent_id=trigger.agent_id,
        agent_version_id=version.id,
        status=RunStatus.queued,
        idempotency_key=f"trigger:{trigger.id}:{event_id}",
        input_payload=payload,
    )
    session.add(run)
    session.flush()

    evt = TriggerEvent(
        workspace_id=trigger.workspace_id,
        trigger_id=trigger.id,
        event_id=event_id,
        run_id=run.id,
        status="accepted",
    )
    session.add(evt)

    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        existing_evt = session.exec(
            select(TriggerEvent).where(
                TriggerEvent.trigger_id == trigger.id,
                TriggerEvent.event_id == event_id,
            )
        ).first()
        existing_run = (
            session.get(Run, existing_evt.run_id)
            if existing_evt and existing_evt.run_id
            else None
        )
        return existing_run, True

    job = Job(
        workspace_id=trigger.workspace_id,
        run_id=run.id,
        status=JobStatus.queued,
    )
    session.add(job)
    session.commit()
    session.refresh(run)
    return run, False


def _cron_field_matches(field: str, value: int) -> bool:
    if field == "*":
        return True
    if field.startswith("*/"):
        step = int(field[2:])
        return step > 0 and value % step == 0
    return int(field) == value


def cron_matches(expr: str, dt: datetime) -> bool:
    parts = expr.strip().split()
    if len(parts) != 5:
        return False
    minute, hour, day, month, weekday = parts
    # Python weekday(): Mon=0..Sun=6 -> cron Sun=0/7, Mon=1..Sat=6
    cron_weekday = (dt.weekday() + 1) % 7
    return (
        _cron_field_matches(minute, dt.minute)
        and _cron_field_matches(hour, dt.hour)
        and _cron_field_matches(day, dt.day)
        and _cron_field_matches(month, dt.month)
        and _cron_field_matches(weekday, cron_weekday)
    )


def poll_due_schedules(session: Session, now: datetime | None = None) -> int:
    current = (now or utc_now()).replace(second=0, microsecond=0)
    triggers = session.exec(
        select(Trigger).where(
            Trigger.trigger_type == TriggerType.schedule,
            Trigger.enabled.is_(True),
        )
    ).all()
    started = 0
    for trig in triggers:
        if not trig.cron_expression:
            continue
        try:
            if cron_matches(trig.cron_expression, current):
                event_id = f"cron:{current.isoformat()}"
                _run, deduped = enqueue_trigger_run(
                    session, trig, event_id=event_id, payload={"scheduled_at": current.isoformat()}
                )
                if not deduped:
                    started += 1
        except Exception as exc:
            _record_trigger_failure(session, trig, str(exc))
    return started


def poll_gmail_trigger(
    session: Session,
    trigger: Trigger,
    list_history_fn: Callable[[str | None], dict[str, Any]],
) -> int:
    """Poll Gmail history from gmail_last_history_id, filtering by gmail_label."""
    try:
        res = list_history_fn(trigger.gmail_last_history_id)
        messages = res.get("messages") or []
        latest_history_id = res.get("history_id")
        started = 0

        for msg in messages:
            labels = set(msg.get("label_ids") or [])
            if trigger.gmail_label and trigger.gmail_label not in labels:
                continue
            msg_id = str(msg["id"])
            _run, deduped = enqueue_trigger_run(
                session,
                trigger,
                event_id=f"gmail:{msg_id}",
                payload=msg,
            )
            if not deduped:
                started += 1

        if latest_history_id:
            trigger.gmail_last_history_id = str(latest_history_id)
            trigger.updated_at = utc_now()
            session.add(trigger)
            session.commit()

        return started
    except Exception as exc:
        _record_trigger_failure(session, trigger, str(exc))
        raise


@router.get("")
def list_triggers(
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> list[dict]:
    rows = session.exec(scoped_select(Trigger, ctx.workspace.id)).all()
    return [
        {
            "id": str(t.id),
            "agent_id": str(t.agent_id),
            "trigger_type": t.trigger_type.value,
            "enabled": t.enabled,
            "cron_expression": t.cron_expression,
            "gmail_label": t.gmail_label,
            "gmail_last_history_id": t.gmail_last_history_id,
            "last_error": t.last_error,
            "last_failed_at": t.last_failed_at.isoformat() if t.last_failed_at else None,
        }
        for t in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_trigger(
    body: TriggerCreateRequest,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    agent = get_scoped_by_id(session, Agent, body.agent_id, ctx.workspace.id)
    if agent is None or agent.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found.")

    plain_secret: str | None = None
    encrypted_secret: str | None = None
    if body.trigger_type == TriggerType.webhook:
        plain_secret = secrets.token_hex(32)
        encrypted_secret = encrypt_secret(plain_secret)

    trigger = Trigger(
        workspace_id=ctx.workspace.id,
        agent_id=agent.id,
        trigger_type=body.trigger_type,
        cron_expression=body.cron_expression,
        encrypted_webhook_secret=encrypted_secret,
        gmail_label=body.gmail_label,
        gmail_last_history_id=body.gmail_last_history_id,
    )
    session.add(trigger)
    session.commit()
    session.refresh(trigger)

    resp: dict[str, Any] = {
        "id": str(trigger.id),
        "agent_id": str(trigger.agent_id),
        "trigger_type": trigger.trigger_type.value,
    }
    if plain_secret is not None:
        resp["webhook_secret"] = plain_secret
    return resp


@router.post("/{trigger_id}/rotate-secret")
def rotate_webhook_secret(
    trigger_id: UUID,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    trigger = get_scoped_by_id(session, Trigger, trigger_id, ctx.workspace.id)
    if trigger is None or trigger.trigger_type != TriggerType.webhook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Webhook trigger not found.",
        )

    new_secret = secrets.token_hex(32)
    trigger.encrypted_webhook_secret = encrypt_secret(new_secret)
    trigger.updated_at = utc_now()
    session.add(trigger)
    session.commit()
    return {"id": str(trigger.id), "webhook_secret": new_secret}


@router.post("/{trigger_id}/fire", status_code=status.HTTP_201_CREATED)
def fire_manual_trigger(
    trigger_id: UUID,
    body: ManualFireRequest,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.builder)
    ),
    session: Session = Depends(get_session),
) -> dict:
    trigger = get_scoped_by_id(session, Trigger, trigger_id, ctx.workspace.id)
    if trigger is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trigger not found.")

    event_id = body.event_id or secrets.token_hex(16)
    run, deduped = enqueue_trigger_run(session, trigger, event_id=event_id, payload=body.payload)
    return {
        "run_id": str(run.id) if run else None,
        "deduplicated": deduped,
    }


@router.post("/webhook/{trigger_id}", status_code=status.HTTP_201_CREATED)
async def receive_webhook(
    trigger_id: UUID,
    request: Request,
    x_webhook_signature: str = Header(..., alias="X-Webhook-Signature"),
    x_webhook_timestamp: str = Header(..., alias="X-Webhook-Timestamp"),
    x_webhook_event_id: str | None = Header(default=None, alias="X-Webhook-Event-Id"),
    session: Session = Depends(get_session),
) -> dict:
    trigger = session.get(Trigger, trigger_id)
    if (
        trigger is None
        or trigger.trigger_type != TriggerType.webhook
        or not trigger.enabled
        or not trigger.encrypted_webhook_secret
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook trigger not found.")

    try:
        ts_int = int(x_webhook_timestamp)
    except ValueError as exc:
        _record_trigger_failure(session, trigger, "Invalid webhook timestamp header.")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid timestamp.") from exc

    now_int = int(datetime.now(timezone.utc).timestamp())
    if abs(now_int - ts_int) > REPLAY_WINDOW_SECONDS:
        _record_trigger_failure(session, trigger, "Webhook timestamp outside replay window.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Webhook timestamp expired (replay protection).",
        )

    raw_body = await request.body()
    secret = decrypt_secret(trigger.encrypted_webhook_secret)
    signed_payload = f"{x_webhook_timestamp}.{raw_body.decode('utf-8', errors='replace')}".encode("utf-8")
    expected_sig = "sha256=" + hmac.new(
        secret.encode("utf-8"), signed_payload, hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(expected_sig, x_webhook_signature):
        _record_trigger_failure(session, trigger, "Invalid webhook HMAC signature.")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid signature.")

    try:
        payload = json.loads(raw_body) if raw_body else {}
    except json.JSONDecodeError:
        payload = {"raw": raw_body.decode("utf-8", errors="replace")}

    event_id = x_webhook_event_id or hashlib.sha256(raw_body).hexdigest()
    run, deduped = enqueue_trigger_run(session, trigger, event_id=event_id, payload=payload)
    if deduped:
        _record_trigger_failure(session, trigger, f"Duplicate webhook event '{event_id}' ignored.")
    return {
        "run_id": str(run.id) if run else None,
        "deduplicated": deduped,
    }
