from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app import auth
from app.db import get_session
from app.main import app
from app.models import WorkspaceRole

PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PUBLIC_KEY = PRIVATE_KEY.public_key()


def make_rs256_token(
    user_id: str,
    email: str,
    exp_delta: timedelta = timedelta(minutes=15),
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "aud": "authenticated",
        "iat": int(now.timestamp()),
        "exp": int((now + exp_delta).timestamp()),
        "user_metadata": {"name": email.split("@")[0]},
    }
    return jwt.encode(payload, PRIVATE_KEY, algorithm="RS256", headers={"kid": "test-kid"})


@pytest.fixture()
def client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    def override_get_session():
        with Session(engine) as session:
            yield session

    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setattr(
        auth,
        "get_jwk_client",
        lambda _url: SimpleNamespace(
            get_signing_key_from_jwt=lambda _tok: SimpleNamespace(key=PUBLIC_KEY)
        ),
    )

    app.dependency_overrides[get_session] = override_get_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_valid_token_and_workspaces(client: TestClient) -> None:
    user_id = str(uuid4())
    token = make_rs256_token(user_id, "owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    me_res = client.get("/me", headers=headers)
    assert me_res.status_code == 200
    assert me_res.json()["user"]["email"] == "owner@example.com"
    assert me_res.json()["workspaces"] == []

    ws_res = client.post("/workspaces", json={"name": "Ops Team"}, headers=headers)
    assert ws_res.status_code == 201
    ws_data = ws_res.json()
    assert ws_data["name"] == "Ops Team"
    assert ws_data["role"] == "owner"

    list_res = client.get("/workspaces", headers=headers)
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1


def test_expired_token_rejected(client: TestClient) -> None:
    expired = make_rs256_token(
        str(uuid4()),
        "expired@example.com",
        exp_delta=timedelta(minutes=-5),
    )
    res = client.get("/me", headers={"Authorization": f"Bearer {expired}"})
    assert res.status_code == 401


def test_wrong_workspace_forbidden(client: TestClient) -> None:
    owner_token = make_rs256_token(str(uuid4()), "owner@example.com")
    outsider_token = make_rs256_token(str(uuid4()), "outsider@example.com")

    ws = client.post(
        "/workspaces",
        json={"name": "Private Workspace"},
        headers={"Authorization": f"Bearer {owner_token}"},
    ).json()

    res = client.get(
        "/memberships",
        headers={
            "Authorization": f"Bearer {outsider_token}",
            "X-Workspace-Id": ws["id"],
        },
    )
    assert res.status_code == 403


def test_wrong_role_forbidden_and_owner_allowed(client: TestClient) -> None:
    owner_token = make_rs256_token(str(uuid4()), "owner@example.com")
    viewer_id = str(uuid4())
    viewer_token = make_rs256_token(viewer_id, "viewer@example.com")

    ws = client.post(
        "/workspaces",
        json={"name": "Team Alpha"},
        headers={"Authorization": f"Bearer {owner_token}"},
    ).json()

    # Ensure viewer profile exists via /me
    assert client.get("/me", headers={"Authorization": f"Bearer {viewer_token}"}).status_code == 200

    # Owner adds viewer
    add_res = client.post(
        "/memberships",
        json={"email": "viewer@example.com", "role": WorkspaceRole.viewer.value},
        headers={
            "Authorization": f"Bearer {owner_token}",
            "X-Workspace-Id": ws["id"],
        },
    )
    assert add_res.status_code == 201
    membership_id = add_res.json()["id"]

    # Viewer can read memberships
    read_res = client.get(
        "/memberships",
        headers={
            "Authorization": f"Bearer {viewer_token}",
            "X-Workspace-Id": ws["id"],
        },
    )
    assert read_res.status_code == 200

    # Viewer cannot add or update memberships (wrong role -> 403)
    forbidden_add = client.post(
        "/memberships",
        json={"email": "someone@example.com", "role": "approver"},
        headers={
            "Authorization": f"Bearer {viewer_token}",
            "X-Workspace-Id": ws["id"],
        },
    )
    assert forbidden_add.status_code == 403

    forbidden_update = client.put(
        f"/memberships/{membership_id}",
        json={"role": "owner"},
        headers={
            "Authorization": f"Bearer {viewer_token}",
            "X-Workspace-Id": ws["id"],
        },
    )
    assert forbidden_update.status_code == 403
