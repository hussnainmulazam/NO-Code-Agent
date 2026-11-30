from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlmodel import Session, select

from app.auth import WorkspaceContext, get_workspace_context, require_role
from app.db import get_scoped_by_id, get_session, scoped_select
from app.models import (
    Approval,
    ApprovalStatus,
    AuditLog,
    Job,
    JobStatus,
    Profile,
    Run,
    RunStatus,
    WorkspaceRole,
    utc_now,
)

router = APIRouter(prefix="/approvals", tags=["approvals"])


class ApproveRequest(BaseModel):
    edited_content: str | None = None


class RejectRequest(BaseModel):
    reason: str


class BulkApproveRequest(BaseModel):
    approval_ids: list[UUID]


def _write_audit(
    session: Session,
    workspace_id: UUID,
    actor: Profile | None,
    action: str,
    target: str,
    details: dict,
) -> None:
    entry = AuditLog(
        workspace_id=workspace_id,
        actor_id=actor.id if actor else None,
        actor_email=actor.email if actor else "system",
        action=action,
        target=target,
        details=details,
    )
    session.add(entry)


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def process_approval_deadlines(
    session: Session,
    now: datetime | None = None,
) -> dict[str, int]:
    """Send reminders near deadline and escalate/expire overdue pending approvals."""
    current = now or utc_now()
    pending = session.exec(
        select(Approval).where(Approval.status == ApprovalStatus.pending)
    ).all()

    reminded = 0
    escalated = 0
    for item in pending:
        if item.deadline is None:
            continue
        deadline = _as_utc(item.deadline)
        if current >= deadline:
            item.status = ApprovalStatus.expired
            item.escalated_at = current
            item.updated_at = current
            session.add(item)

            run = session.get(Run, item.run_id)
            if run is not None and run.status == RunStatus.waiting_approval:
                run.status = RunStatus.failed
                run.error_message = "Approval timed out and was escalated."
                run.updated_at = current
                session.add(run)

            _write_audit(
                session,
                workspace_id=item.workspace_id,
                actor=None,
                action="approval.escalated",
                target=f"approval:{item.id}",
                details={"run_id": str(item.run_id)},
            )
            escalated += 1
        elif item.reminded_at is None and deadline - current <= timedelta(hours=1):
            item.reminded_at = current
            item.updated_at = current
            session.add(item)
            reminded += 1

    if reminded or escalated:
        session.commit()

    return {"reminded": reminded, "escalated": escalated}


@router.get("")
def list_approvals(
    filter: str = Query(default="pending"),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> list[dict]:
    stmt = scoped_select(Approval, ctx.workspace.id).order_by(Approval.created_at.desc())
    if filter == "pending":
        stmt = stmt.where(Approval.status == ApprovalStatus.pending)
    elif filter == "decided":
        stmt = stmt.where(Approval.status != ApprovalStatus.pending)
    elif filter == "mine":
        stmt = stmt.where(Approval.decided_by == ctx.user.id)

    rows = session.exec(stmt).all()
    profiles = {
        p.id: p.email
        for p in session.exec(select(Profile)).all()
    }

    result = []
    for a in rows:
        decisions = []
        if a.decided_at is not None:
            decisions.append(
                {
                    "id": str(a.id),
                    "decision": (
                        "edited_and_approved"
                        if a.status == ApprovalStatus.approved and a.edited_payload is not None
                        else a.status.value
                    ),
                    "decided_by": profiles.get(a.decided_by, "Approver")
                    if a.decided_by
                    else "System",
                    "reason": a.decision_reason,
                    "decided_at": a.decided_at.isoformat(),
                }
            )
        result.append(
            {
                "id": str(a.id),
                "run_id": str(a.run_id),
                "agent_name": a.agent_name,
                "action_type": a.action_type,
                "status": a.status.value,
                "what": a.reason,
                "why": a.reason,
                "content": a.edited_payload if a.edited_payload is not None else a.rendered_preview,
                "run_context": f"Run {a.run_id} · Step {a.step_id}",
                "expires_at": a.deadline.isoformat() if a.deadline else None,
                "created_at": a.created_at.isoformat(),
                "decisions": decisions,
            }
        )
    return result


@router.post("/{approval_id}/approve")
def approve_item(
    approval_id: UUID,
    body: ApproveRequest,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.approver)
    ),
    session: Session = Depends(get_session),
) -> dict:
    approval = get_scoped_by_id(session, Approval, approval_id, ctx.workspace.id)
    if approval is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found."
        )
    if approval.status != ApprovalStatus.pending:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Approval has already been decided.",
        )

    now = utc_now()
    approval.status = ApprovalStatus.approved
    approval.decided_by = ctx.user.id
    approval.decided_at = now
    if body.edited_content is not None:
        approval.edited_payload = body.edited_content
    approval.updated_at = now
    session.add(approval)

    action_name = (
        "approval.edited_and_approved"
        if body.edited_content is not None
        else "approval.approved"
    )
    _write_audit(
        session,
        workspace_id=ctx.workspace.id,
        actor=ctx.user,
        action=action_name,
        target=f"approval:{approval.id}",
        details={"run_id": str(approval.run_id)},
    )

    run = get_scoped_by_id(session, Run, approval.run_id, ctx.workspace.id)
    if run is not None:
        run.status = RunStatus.queued
        run.updated_at = now
        session.add(run)
        job = Job(
            workspace_id=ctx.workspace.id,
            run_id=run.id,
            status=JobStatus.queued,
        )
        session.add(job)

    session.commit()
    return {
        "id": str(approval.id),
        "status": approval.status.value,
        "run_id": str(approval.run_id),
    }


@router.post("/{approval_id}/reject")
def reject_item(
    approval_id: UUID,
    body: RejectRequest,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.approver)
    ),
    session: Session = Depends(get_session),
) -> dict:
    reason = body.reason.strip()
    if not reason:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rejection reason is required.",
        )

    approval = get_scoped_by_id(session, Approval, approval_id, ctx.workspace.id)
    if approval is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found."
        )
    if approval.status != ApprovalStatus.pending:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Approval has already been decided.",
        )

    now = utc_now()
    approval.status = ApprovalStatus.rejected
    approval.decided_by = ctx.user.id
    approval.decided_at = now
    approval.decision_reason = reason
    approval.updated_at = now
    session.add(approval)

    _write_audit(
        session,
        workspace_id=ctx.workspace.id,
        actor=ctx.user,
        action="approval.rejected",
        target=f"approval:{approval.id}",
        details={"run_id": str(approval.run_id), "reason": reason},
    )

    run = get_scoped_by_id(session, Run, approval.run_id, ctx.workspace.id)
    if run is not None:
        run.status = RunStatus.failed
        run.error_message = f"Rejected: {reason}"
        run.updated_at = now
        session.add(run)

    session.commit()
    return {
        "id": str(approval.id),
        "status": approval.status.value,
        "run_id": str(approval.run_id),
    }


@router.post("/bulk-approve")
def bulk_approve(
    body: BulkApproveRequest,
    ctx: WorkspaceContext = Depends(
        require_role(WorkspaceRole.owner, WorkspaceRole.approver)
    ),
    session: Session = Depends(get_session),
) -> dict:
    approved_count = 0
    now = utc_now()
    for aid in body.approval_ids:
        approval = get_scoped_by_id(session, Approval, aid, ctx.workspace.id)
        if approval is None or approval.status != ApprovalStatus.pending:
            continue
        approval.status = ApprovalStatus.approved
        approval.decided_by = ctx.user.id
        approval.decided_at = now
        approval.updated_at = now
        session.add(approval)
        _write_audit(
            session,
            workspace_id=ctx.workspace.id,
            actor=ctx.user,
            action="approval.bulk_approved",
            target=f"approval:{approval.id}",
            details={"run_id": str(approval.run_id)},
        )
        run = get_scoped_by_id(session, Run, approval.run_id, ctx.workspace.id)
        if run is not None:
            run.status = RunStatus.queued
            run.updated_at = now
            session.add(run)
            session.add(
                Job(
                    workspace_id=ctx.workspace.id,
                    run_id=run.id,
                    status=JobStatus.queued,
                )
            )
        approved_count += 1

    session.commit()
    return {"approved_count": approved_count}
