from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlmodel import Session, select

from app.auth import WorkspaceContext, get_workspace_context, require_role
from app.db import get_session
from app.models import Notification, WorkspaceRole, utc_now
from app.notifications import get_or_create_preference, send_daily_digests

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationPreferenceUpdate(BaseModel):
    in_app_approvals: bool | None = None
    email_approvals: bool | None = None
    daily_digest: bool | None = None
    run_failed_alerts: bool | None = None
    spend_cap_alerts: bool | None = None


def _serialize_notification(n: Notification) -> dict:
    return {
        "id": str(n.id),
        "type": n.type.value,
        "title": n.title,
        "body": n.body,
        "link_url": n.link_url,
        "approval_id": str(n.approval_id) if n.approval_id else None,
        "run_id": str(n.run_id) if n.run_id else None,
        "email_sent": n.email_sent,
        "read": n.read_at is not None,
        "read_at": n.read_at.isoformat() if n.read_at else None,
        "created_at": n.created_at.isoformat(),
    }


@router.get("")
def list_notifications(
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> dict:
    items = list(
        session.exec(
            select(Notification)
            .where(
                Notification.workspace_id == ctx.workspace.id,
                Notification.user_id == ctx.user.id,
            )
            .order_by(Notification.created_at.desc())
            .limit(50)
        ).all()
    )
    unread_count = sum(1 for item in items if item.read_at is None)
    return {
        "unread_count": unread_count,
        "items": [_serialize_notification(item) for item in items],
    }


@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: UUID,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> dict:
    notif = session.get(Notification, notification_id)
    if (
        notif is None
        or notif.workspace_id != ctx.workspace.id
        or notif.user_id != ctx.user.id
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        )
    if notif.read_at is None:
        notif.read_at = utc_now()
        session.add(notif)
        session.commit()
        session.refresh(notif)
    return _serialize_notification(notif)


@router.post("/read-all")
def mark_all_notifications_read(
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> dict:
    unread = list(
        session.exec(
            select(Notification).where(
                Notification.workspace_id == ctx.workspace.id,
                Notification.user_id == ctx.user.id,
                Notification.read_at.is_(None),
            )
        ).all()
    )
    now = utc_now()
    for notif in unread:
        notif.read_at = now
        session.add(notif)
    session.commit()
    return {"marked_read": len(unread)}


@router.get("/preferences")
def get_notification_preferences(
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> dict:
    pref = get_or_create_preference(session, ctx.workspace.id, ctx.user.id)
    return {
        "in_app_approvals": pref.in_app_approvals,
        "email_approvals": pref.email_approvals,
        "daily_digest": pref.daily_digest,
        "run_failed_alerts": pref.run_failed_alerts,
        "spend_cap_alerts": pref.spend_cap_alerts,
    }


@router.put("/preferences")
def update_notification_preferences(
    body: NotificationPreferenceUpdate,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> dict:
    pref = get_or_create_preference(session, ctx.workspace.id, ctx.user.id)
    for field in (
        "in_app_approvals",
        "email_approvals",
        "daily_digest",
        "run_failed_alerts",
        "spend_cap_alerts",
    ):
        val = getattr(body, field)
        if val is not None:
            setattr(pref, field, val)
    pref.updated_at = utc_now()
    session.add(pref)
    session.commit()
    session.refresh(pref)
    return {
        "in_app_approvals": pref.in_app_approvals,
        "email_approvals": pref.email_approvals,
        "daily_digest": pref.daily_digest,
        "run_failed_alerts": pref.run_failed_alerts,
        "spend_cap_alerts": pref.spend_cap_alerts,
    }


@router.post("/digest/run")
def run_daily_digest(
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.owner)),
    session: Session = Depends(get_session),
) -> dict:
    created = send_daily_digests(session, workspace_id=ctx.workspace.id)
    return {"sent_count": len(created)}
