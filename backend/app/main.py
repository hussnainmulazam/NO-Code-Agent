import os
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlmodel import Session, select

from app.auth import (
    WorkspaceContext,
    get_current_user,
    get_workspace_context,
    require_role,
)
from app.db import get_scoped_by_id, get_session, list_scoped
from app.env_check import validate_environment
from app.models import Membership, Profile, Workspace, WorkspaceRole, utc_now
from app.routers.agents import router as agents_router
from app.routers.approvals import router as approvals_router
from app.routers.connections import router as connections_router
from app.routers.notifications import router as notifications_router
from app.routers.runs import router as runs_router
from app.routers.settings import router as settings_router
from app.routers.templates import router as templates_router
from app.routers.triggers import router as triggers_router
from app.routers.usage import router as usage_router

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Validate environment on startup (skip in test runner unless desired)
    if not os.getenv("PYTEST_CURRENT_TEST"):
        errors = validate_environment()
        if errors:
            msg = "\n".join(f" - {e}" for e in errors)
            raise RuntimeError(f"Startup blocked due to invalid environment variables:\n{msg}")
    yield

app = FastAPI(title="Handoff API", version="0.1.0", lifespan=lifespan)
app.include_router(agents_router)
app.include_router(approvals_router)
app.include_router(connections_router)
app.include_router(notifications_router)
app.include_router(runs_router)
app.include_router(settings_router)
app.include_router(templates_router)
app.include_router(triggers_router)
app.include_router(usage_router)

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,https://nocodeagentone.vercel.app",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class WorkspaceCreate(BaseModel):
    name: str


class MembershipCreate(BaseModel):
    email: str
    role: WorkspaceRole = WorkspaceRole.approver


class MembershipUpdate(BaseModel):
    role: WorkspaceRole


@app.get("/health")
def health_check() -> dict[str, str]:
    """Return service health status."""
    return {"status": "ok"}


@app.get("/me")
def get_me(
    current_user: Profile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.exec(
        select(Membership, Workspace)
        .join(Workspace, Membership.workspace_id == Workspace.id)
        .where(Membership.user_id == current_user.id)
    ).all()

    return {
        "user": {
            "id": str(current_user.id),
            "email": current_user.email,
            "name": current_user.name,
        },
        "workspaces": [
            {
                "id": str(ws.id),
                "name": ws.name,
                "role": m.role.value,
            }
            for m, ws in rows
        ],
    }


@app.get("/workspaces")
def list_workspaces(
    current_user: Profile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[dict]:
    rows = session.exec(
        select(Membership, Workspace)
        .join(Workspace, Membership.workspace_id == Workspace.id)
        .where(Membership.user_id == current_user.id)
    ).all()
    return [
        {
            "id": str(ws.id),
            "name": ws.name,
            "role": m.role.value,
        }
        for m, ws in rows
    ]


@app.post("/workspaces", status_code=status.HTTP_201_CREATED)
def create_workspace(
    body: WorkspaceCreate,
    current_user: Profile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    name = body.name.strip()
    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workspace name is required.",
        )

    workspace = Workspace(name=name)
    session.add(workspace)
    session.flush()

    membership = Membership(
        workspace_id=workspace.id,
        user_id=current_user.id,
        role=WorkspaceRole.owner,
    )
    session.add(membership)
    session.commit()
    session.refresh(workspace)

    return {
        "id": str(workspace.id),
        "name": workspace.name,
        "role": membership.role.value,
    }


@app.get("/memberships")
def list_memberships(
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: Session = Depends(get_session),
) -> list[dict]:
    memberships = list_scoped(session, Membership, ctx.workspace.id)
    result = []
    for m in memberships:
        profile = session.get(Profile, m.user_id)
        result.append(
            {
                "id": str(m.id),
                "user_id": str(m.user_id),
                "email": profile.email if profile else "",
                "name": profile.name if profile else None,
                "role": m.role.value,
            }
        )
    return result


@app.post("/memberships", status_code=status.HTTP_201_CREATED)
def add_membership(
    body: MembershipCreate,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.owner)),
    session: Session = Depends(get_session),
) -> dict:
    email = body.email.strip().lower()
    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Member email is required.",
        )

    profile = session.exec(select(Profile).where(Profile.email == email)).first()
    if profile is None:
        profile = Profile(email=email)
        session.add(profile)
        session.flush()

    existing = session.exec(
        select(Membership).where(
            Membership.workspace_id == ctx.workspace.id,
            Membership.user_id == profile.id,
        )
    ).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this workspace.",
        )

    membership = Membership(
        workspace_id=ctx.workspace.id,
        user_id=profile.id,
        role=body.role,
    )
    session.add(membership)
    session.commit()
    session.refresh(membership)

    return {
        "id": str(membership.id),
        "user_id": str(profile.id),
        "email": profile.email,
        "role": membership.role.value,
    }


@app.put("/memberships/{member_id}")
def update_membership_role(
    member_id: UUID,
    body: MembershipUpdate,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.owner)),
    session: Session = Depends(get_session),
) -> dict:
    membership = get_scoped_by_id(session, Membership, member_id, ctx.workspace.id)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Membership not found.",
        )

    membership.role = body.role
    membership.updated_at = utc_now()
    session.add(membership)
    session.commit()
    session.refresh(membership)

    return {
        "id": str(membership.id),
        "role": membership.role.value,
    }


@app.delete("/memberships/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_membership(
    member_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.owner)),
    session: Session = Depends(get_session),
) -> Response:
    membership = get_scoped_by_id(session, Membership, member_id, ctx.workspace.id)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Membership not found.",
        )

    session.delete(membership)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
