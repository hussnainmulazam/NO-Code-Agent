import logging
import os
import smtplib
from email.message import EmailMessage
from typing import Callable
from uuid import UUID

from sqlmodel import Session, select

from app.models import (
    Approval,
    ApprovalStatus,
    Membership,
    Notification,
    NotificationPreference,
    NotificationType,
    Profile,
    Run,
    WorkspaceRole,
    utc_now,
)

logger = logging.getLogger("handoff.notifications")

EmailFn = Callable[[str, str, str], bool]

# Generic subject lines — never include user/agent message content in email subjects.
SUBJECT_APPROVAL_WAITING = "Handoff: Approval waiting for your review"
SUBJECT_DAILY_DIGEST = "Handoff: Daily digest of pending items"
SUBJECT_RUN_FAILED = "Handoff: Agent run failed"
SUBJECT_SPEND_CAP_CLOSE = "Handoff: Spend cap threshold reached"


def default_email_sender(to_email: str, subject: str, body: str) -> bool:
    """Send an email via SMTP if configured; returns False cleanly when unconfigured."""
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    if not smtp_host or not to_email:
        return False

    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASS", "").strip()
    from_email = os.getenv("SMTP_FROM", smtp_user or "noreply@handoff.local")

    msg = EmailMessage()
    msg["From"] = from_email
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            if smtp_user and smtp_pass:
                server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        return True
    except Exception:
        logger.warning("Failed to send notification email to %s", to_email)
        return False


def _full_link(path: str) -> str:
    base = os.getenv("APP_BASE_URL", "").strip().rstrip("/")
    return f"{base}{path}" if base else path


def get_or_create_preference(
    session: Session,
    workspace_id: UUID,
    user_id: UUID,
) -> NotificationPreference:
    pref = session.exec(
        select(NotificationPreference).where(
            NotificationPreference.workspace_id == workspace_id,
            NotificationPreference.user_id == user_id,
        )
    ).first()
    if pref is not None:
        return pref
    pref = NotificationPreference(workspace_id=workspace_id, user_id=user_id)
    session.add(pref)
    session.commit()
    session.refresh(pref)
    return pref


def _workspace_recipients(
    session: Session,
    workspace_id: UUID,
    roles: tuple[WorkspaceRole, ...],
) -> list[tuple[Membership, Profile | None]]:
    memberships = list(
        session.exec(
            select(Membership).where(
                Membership.workspace_id == workspace_id,
                Membership.role.in_(roles),
            )
        ).all()
    )
    return [(m, session.get(Profile, m.user_id)) for m in memberships]


def notify_approval_waiting(
    session: Session,
    approval: Approval,
    email_fn: EmailFn | None = None,
) -> list[Notification]:
    """Notify workspace owners & approvers (in-app and/or email) of a waiting approval."""
    send_email = email_fn or default_email_sender
    link_url = f"/approvals?approvalId={approval.id}"
    subject = SUBJECT_APPROVAL_WAITING
    body_text = (
        f"An agent step ({approval.step_id}) is paused and waiting for approval.\n"
        f"Review and decide here: {_full_link(link_url)}"
    )
    created: list[Notification] = []

    for membership, profile in _workspace_recipients(
        session,
        approval.workspace_id,
        (WorkspaceRole.owner, WorkspaceRole.approver),
    ):
        pref = get_or_create_preference(session, approval.workspace_id, membership.user_id)
        emailed = False
        if pref.email_approvals and profile and profile.email:
            emailed = send_email(profile.email, subject, body_text)

        if pref.in_app_approvals:
            notif = Notification(
                workspace_id=approval.workspace_id,
                user_id=membership.user_id,
                type=NotificationType.approval_waiting,
                title="Approval waiting for review",
                body=f"Step '{approval.step_id}' requires approval before continuing.",
                link_url=link_url,
                approval_id=approval.id,
                run_id=approval.run_id,
                email_sent=emailed,
                email_subject=subject if emailed else None,
            )
            session.add(notif)
            created.append(notif)

    session.commit()
    for notif in created:
        session.refresh(notif)
    return created


def notify_run_failed(
    session: Session,
    run: Run,
    email_fn: EmailFn | None = None,
) -> list[Notification]:
    """Notify workspace members with run_failed_alerts enabled when a run fails."""
    send_email = email_fn or default_email_sender
    link_url = f"/runs/{run.id}"
    subject = SUBJECT_RUN_FAILED
    body_text = (
        f"Run {run.id} failed.\n"
        f"Inspect the run timeline here: {_full_link(link_url)}"
    )
    created: list[Notification] = []

    for membership, profile in _workspace_recipients(
        session,
        run.workspace_id,
        (WorkspaceRole.owner, WorkspaceRole.builder, WorkspaceRole.approver),
    ):
        pref = get_or_create_preference(session, run.workspace_id, membership.user_id)
        if not pref.run_failed_alerts:
            continue

        emailed = False
        if profile and profile.email:
            emailed = send_email(profile.email, subject, body_text)

        notif = Notification(
            workspace_id=run.workspace_id,
            user_id=membership.user_id,
            type=NotificationType.run_failed,
            title="Agent run failed",
            body=f"Run {str(run.id)[:8]} ended with an error. Open the run to inspect or retry.",
            link_url=link_url,
            run_id=run.id,
            email_sent=emailed,
            email_subject=subject if emailed else None,
        )
        session.add(notif)
        created.append(notif)

    session.commit()
    for notif in created:
        session.refresh(notif)
    return created


def notify_spend_cap_close(
    session: Session,
    workspace_id: UUID,
    *,
    scope: str,
    spend_usd: float,
    cap_usd: float,
    run_id: UUID | None = None,
    email_fn: EmailFn | None = None,
) -> list[Notification]:
    """Notify workspace owners when spend reaches >= 80% of cap (deduped while unread)."""
    send_email = email_fn or default_email_sender
    link_url = f"/runs/{run_id}" if run_id else "/usage"
    pct = int(round((spend_usd / cap_usd) * 100)) if cap_usd > 0 else 100
    subject = SUBJECT_SPEND_CAP_CLOSE
    body_text = (
        f"{scope.capitalize()} spend is at ${spend_usd:.2f} of ${cap_usd:.2f} ({pct}%).\n"
        f"Review limits here: {_full_link(link_url)}"
    )
    created: list[Notification] = []

    for membership, profile in _workspace_recipients(
        session,
        workspace_id,
        (WorkspaceRole.owner,),
    ):
        pref = get_or_create_preference(session, workspace_id, membership.user_id)
        if not pref.spend_cap_alerts:
            continue

        existing_unread = session.exec(
            select(Notification).where(
                Notification.workspace_id == workspace_id,
                Notification.user_id == membership.user_id,
                Notification.type == NotificationType.spend_cap_close,
                Notification.read_at.is_(None),
            )
        ).first()
        if existing_unread is not None:
            continue

        emailed = False
        if profile and profile.email:
            emailed = send_email(profile.email, subject, body_text)

        notif = Notification(
            workspace_id=workspace_id,
            user_id=membership.user_id,
            type=NotificationType.spend_cap_close,
            title="Spend cap threshold reached",
            body=f"{scope.capitalize()} spend reached {pct}% (${spend_usd:.2f} / ${cap_usd:.2f}).",
            link_url=link_url,
            run_id=run_id,
            email_sent=emailed,
            email_subject=subject if emailed else None,
        )
        session.add(notif)
        created.append(notif)

    session.commit()
    for notif in created:
        session.refresh(notif)
    return created


def send_daily_digests(
    session: Session,
    workspace_id: UUID | None = None,
    email_fn: EmailFn | None = None,
) -> list[Notification]:
    """Send a daily digest of pending approvals to opted-in owners & approvers."""
    send_email = email_fn or default_email_sender
    stmt = select(Approval).where(Approval.status == ApprovalStatus.pending)
    if workspace_id is not None:
        stmt = stmt.where(Approval.workspace_id == workspace_id)
    pending = list(session.exec(stmt).all())
    if not pending:
        return []

    by_workspace: dict[UUID, list[Approval]] = {}
    for appr in pending:
        by_workspace.setdefault(appr.workspace_id, []).append(appr)

    created: list[Notification] = []
    for ws_id, items in by_workspace.items():
        count = len(items)
        link_url = "/approvals"
        subject = SUBJECT_DAILY_DIGEST
        body_text = (
            f"You have {count} pending approval(s) waiting in your workspace.\n"
            f"Review them here: {_full_link(link_url)}"
        )

        for membership, profile in _workspace_recipients(
            session,
            ws_id,
            (WorkspaceRole.owner, WorkspaceRole.approver),
        ):
            pref = get_or_create_preference(session, ws_id, membership.user_id)
            if not pref.daily_digest:
                continue

            emailed = False
            if profile and profile.email:
                emailed = send_email(profile.email, subject, body_text)

            notif = Notification(
                workspace_id=ws_id,
                user_id=membership.user_id,
                type=NotificationType.daily_digest,
                title=f"Daily digest: {count} pending approval(s)",
                body=f"{count} item(s) are waiting for human approval.",
                link_url=link_url,
                email_sent=emailed,
                email_subject=subject if emailed else None,
            )
            session.add(notif)
            created.append(notif)

    session.commit()
    for notif in created:
        session.refresh(notif)
    return created
