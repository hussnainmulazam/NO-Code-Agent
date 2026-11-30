import hashlib
import secrets
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlmodel import Session

from app.auth import (
    WorkspaceContext,
    get_current_user,
    get_workspace_context,
    require_role,
)
from app.db import get_scoped_by_id, get_session, list_scoped, scoped_select
from app.models import (
    ApiKey,
    AuditLog,
    Membership,
    Profile,
    WorkspaceRole,
    utc_now,
)

router = APIRouter(tags=["settings"])


class WorkspaceUpdateRequest(BaseModel):
    name: str


class ApiKeyCreateRequest(BaseModel):
    name: str


@router.get("/settings")
def get_settings(
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> dict:
    memberships = list_scoped(session, Membership, ctx.workspace.id)
    members = []
    for m in memberships:
        prof = session.get(Profile, m.user_id)
        members.append(
            {
                "id": str(m.id),
                "email": prof.email if prof else "",
                "name": prof.name if prof else None,
                "role": m.role.value,
            }
        )

    keys = list_scoped(session, ApiKey, ctx.workspace.id)
    audits = session.exec(
        scoped_select(AuditLog, ctx.workspace.id).order_by(AuditLog.created_at.desc())
    ).all()

    return {
        "workspace": {
            "id": str(ctx.workspace.id),
            "name": ctx.workspace.name,
        },
        "members": members,
        "api_keys": [
            {
                "id": str(k.id),
                "name": k.name,
                "prefix": k.prefix,
                "created_at": k.created_at.isoformat(),
            }
            for k in keys
        ],
        "audit_logs": [
            {
                "id": str(a.id),
                "actor": a.actor_email,
                "action": a.action,
                "target": a.target,
                "created_at": a.created_at.isoformat(),
            }
            for a in audits
        ],
    }


@router.put("/workspace")
def update_workspace(
    body: WorkspaceUpdateRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.owner)),
    session: Session = Depends(get_session),
) -> dict:
    name = body.name.strip()
    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workspace name is required.",
        )
    ws = ctx.workspace
    ws.name = name
    ws.updated_at = utc_now()
    session.add(ws)
    session.commit()
    return {"id": str(ws.id), "name": ws.name}


@router.post("/api-keys", status_code=status.HTTP_201_CREATED)
def create_api_key(
    body: ApiKeyCreateRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.owner)),
    session: Session = Depends(get_session),
) -> dict:
    name = body.name.strip()
    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="API key name is required.",
        )
    raw_secret = f"hf_{secrets.token_hex(24)}"
    prefix = raw_secret[:10]
    hashed = hashlib.sha256(raw_secret.encode("utf-8")).hexdigest()

    key = ApiKey(
        workspace_id=ctx.workspace.id,
        name=name,
        prefix=prefix,
        hashed_key=hashed,
    )
    session.add(key)
    session.commit()
    session.refresh(key)
    return {
        "id": str(key.id),
        "name": key.name,
        "prefix": key.prefix,
        "secret": raw_secret,
        "created_at": key.created_at.isoformat(),
    }


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(
    key_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.owner)),
    session: Session = Depends(get_session),
) -> Response:
    key = get_scoped_by_id(session, ApiKey, key_id, ctx.workspace.id)
    if key is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found.")
    session.delete(key)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/account", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    current_user: Profile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    session.delete(current_user)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
