import os
import re
from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from sqlmodel import Session, select

from app.db import get_session
from app.models import Membership, Profile, Workspace, WorkspaceRole, utc_now

bearer_scheme = HTTPBearer(auto_error=False)


@lru_cache(maxsize=4)
def get_jwk_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url, cache_keys=True)


def verify_supabase_token(token: str) -> dict:
    """Verify a Supabase Auth JWT using JWKS (asymmetric) or HS256 secret."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc

    alg = header.get("alg", "")
    options = {"verify_aud": True}

    try:
        if alg == "HS256":
            jwt_secret = os.getenv("SUPABASE_JWT_SECRET", "")
            if not jwt_secret:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="HS256 signing secret is not configured.",
                )
            return jwt.decode(
                token,
                jwt_secret,
                algorithms=["HS256"],
                audience="authenticated",
                options=options,
            )

        supabase_url = re.sub(
            r"/rest/v1/?$", "", os.getenv("SUPABASE_URL", "").strip()
        ).rstrip("/")
        if not supabase_url:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="SUPABASE_URL is not configured for JWKS verification.",
            )
        jwks_url = f"{supabase_url}/auth/v1/.well-known/jwks.json"
        signing_key = get_jwk_client(jwks_url).get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256", "ES256"],
            audience="authenticated",
            options=options,
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired.",
        ) from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc


def _extract_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
) -> str:
    if credentials and credentials.credentials:
        return credentials.credentials
    cookie_token = request.cookies.get("sb-access-token")
    if cookie_token:
        return cookie_token
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing authentication token.",
    )


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: Session = Depends(get_session),
) -> Profile:
    token = _extract_token(request, credentials)
    claims = verify_supabase_token(token)

    sub = claims.get("sub")
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject claim.",
        )

    try:
        user_id = UUID(str(sub))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user identifier in token.",
        ) from exc

    email = claims.get("email") or f"{user_id}@unknown.local"
    metadata = claims.get("user_metadata") or {}
    name = metadata.get("name") or metadata.get("full_name")

    profile = session.get(Profile, user_id)
    if profile is None:
        profile = Profile(id=user_id, email=email, name=name)
        session.add(profile)
        session.commit()
        session.refresh(profile)
    elif profile.email != email or (name and profile.name != name):
        profile.email = email
        if name:
            profile.name = name
        profile.updated_at = utc_now()
        session.add(profile)
        session.commit()
        session.refresh(profile)

    return profile


@dataclass
class WorkspaceContext:
    workspace: Workspace
    membership: Membership
    role: WorkspaceRole
    user: Profile


def get_workspace_context(
    x_workspace_id: UUID = Header(..., alias="X-Workspace-Id"),
    current_user: Profile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> WorkspaceContext:
    membership = session.exec(
        select(Membership).where(
            Membership.workspace_id == x_workspace_id,
            Membership.user_id == current_user.id,
        )
    ).first()
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this workspace.",
        )

    workspace = session.get(Workspace, x_workspace_id)
    if workspace is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found.",
        )

    return WorkspaceContext(
        workspace=workspace,
        membership=membership,
        role=membership.role,
        user=current_user,
    )


def require_role(*allowed_roles: WorkspaceRole):
    def dependency(
        ctx: WorkspaceContext = Depends(get_workspace_context),
    ) -> WorkspaceContext:
        if ctx.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your workspace role does not permit this action.",
            )
        return ctx

    return dependency
