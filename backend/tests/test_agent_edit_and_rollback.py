from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app import auth
from app.db import get_session
from app.main import app
from app.models import Run, RunStatus

PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PUBLIC_KEY = PRIVATE_KEY.public_key()


def make_token(user_id: str, email: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": user_id,
            "email": email,
            "aud": "authenticated",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=15)).timestamp()),
        },
        PRIVATE_KEY,
        algorithm="RS256",
        headers={"kid": "test-kid"},
    )


@pytest.fixture()
def client_and_engine(monkeypatch):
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
        yield test_client, engine
    app.dependency_overrides.clear()


def _headers(token: str, workspace_id: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if workspace_id:
        headers["X-Workspace-Id"] = workspace_id
    return headers


def _v1_steps() -> list[dict]:
    return [
        {"id": "s1", "type": "trigger", "title": "Manual start", "trigger_type": "manual"},
        {"id": "s2", "type": "ai_task", "title": "Summarize", "instructions": "Summarize input v1"},
        {"id": "s3", "type": "end", "title": "Done"},
    ]


def _v2_steps() -> list[dict]:
    return [
        {"id": "s1", "type": "trigger", "title": "Manual start", "trigger_type": "manual"},
        {"id": "s2", "type": "ai_task", "title": "Summarize", "instructions": "Summarize input v2"},
        {"id": "s_new", "type": "wait", "title": "Pause briefly", "duration_seconds": 5},
        {"id": "s4", "type": "end", "title": "Done"},
    ]


def _create_agent_with_v1_and_v2_draft(client: TestClient, token: str) -> tuple[str, str]:
    ws_resp = client.post("/workspaces", json={"name": "Ops"}, headers=_headers(token))
    assert ws_resp.status_code == 201
    workspace_id = ws_resp.json()["id"]
    headers = _headers(token, workspace_id)

    create_resp = client.post(
        "/agents",
        headers=headers,
        json={
            "name": "Editor Test Agent",
            "description": "Tests editing, diffing, and rollback",
            "steps": _v1_steps(),
        },
    )
    assert create_resp.status_code == 201
    agent_id = create_resp.json()["id"]

    pub_resp = client.post(f"/agents/{agent_id}/publish", headers=headers)
    assert pub_resp.status_code == 200
    assert pub_resp.json()["version_number"] == 1

    draft_resp = client.put(
        f"/agents/{agent_id}",
        headers=headers,
        json={"name": "Editor Test Agent", "steps": _v2_steps()},
    )
    assert draft_resp.status_code == 200
    return agent_id, workspace_id


def test_get_agent_shows_published_and_draft_and_diff(client_and_engine) -> None:
    client, _ = client_and_engine
    token = make_token(str(uuid4()), "editor@example.com")
    agent_id, workspace_id = _create_agent_with_v1_and_v2_draft(client, token)
    headers = _headers(token, workspace_id)

    detail = client.get(f"/agents/{agent_id}", headers=headers)
    assert detail.status_code == 200
    body = detail.json()
    assert body["has_pending_approval"] is False
    assert body["published_version"]["version_number"] == 1
    assert body["draft_version"]["version_number"] == 2
    assert [s["id"] for s in body["steps"]] == ["s1", "s2", "s_new", "s4"]

    diff_resp = client.get(
        f"/agents/{agent_id}/versions/diff",
        params={"from_version": 1, "to_version": 2},
        headers=headers,
    )
    assert diff_resp.status_code == 200
    changes = {c["step_id"]: c for c in diff_resp.json()["changes"]}
    assert changes["s2"]["change_type"] == "modified"
    assert changes["s3"]["change_type"] == "removed"
    assert changes["s_new"]["change_type"] == "added"


def test_rollback_creates_new_version_without_mutating_old_versions(client_and_engine) -> None:
    client, _ = client_and_engine
    token = make_token(str(uuid4()), "rollback@example.com")
    agent_id, workspace_id = _create_agent_with_v1_and_v2_draft(client, token)
    headers = _headers(token, workspace_id)

    pub2 = client.post(f"/agents/{agent_id}/publish", headers=headers)
    assert pub2.status_code == 200
    assert pub2.json()["version_number"] == 2

    rb_resp = client.post(f"/agents/{agent_id}/rollback/1", headers=headers)
    assert rb_resp.status_code == 200
    rb_body = rb_resp.json()
    assert rb_body["status"] == "live"
    assert rb_body["version_number"] == 3
    assert rb_body["rolled_back_from"] == 1

    versions_resp = client.get(f"/agents/{agent_id}/versions", headers=headers)
    assert versions_resp.status_code == 200
    by_num = {v["version_number"]: v for v in versions_resp.json()}
    assert set(by_num.keys()) == {1, 2, 3}
    assert by_num[3]["steps"] == by_num[1]["steps"]
    assert by_num[1]["steps"] != by_num[2]["steps"]
    assert by_num[3]["status"] == "published"


def test_mid_approval_run_blocks_edit_and_rollback(client_and_engine) -> None:
    client, engine = client_and_engine
    token = make_token(str(uuid4()), "approval-lock@example.com")
    agent_id, workspace_id = _create_agent_with_v1_and_v2_draft(client, token)
    headers = _headers(token, workspace_id)

    pre_detail = client.get(f"/agents/{agent_id}", headers=headers)
    assert pre_detail.status_code == 200
    published_version_id = pre_detail.json()["published_version"]["id"]

    with Session(engine) as session:
        run = Run(
            workspace_id=UUID(workspace_id),
            agent_id=UUID(agent_id),
            agent_version_id=UUID(published_version_id),
            status=RunStatus.waiting_approval,
        )
        session.add(run)
        session.commit()
        run_id = run.id

    detail = client.get(f"/agents/{agent_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["has_pending_approval"] is True

    blocked_edit = client.put(
        f"/agents/{agent_id}",
        headers=headers,
        json={"name": "Blocked Edit", "steps": _v1_steps()},
    )
    assert blocked_edit.status_code == 409

    blocked_rollback = client.post(f"/agents/{agent_id}/rollback/1", headers=headers)
    assert blocked_rollback.status_code == 409

    with Session(engine) as session:
        db_run = session.get(Run, run_id)
        assert db_run is not None
        db_run.status = RunStatus.succeeded
        session.add(db_run)
        session.commit()

    allowed_edit = client.put(
        f"/agents/{agent_id}",
        headers=headers,
        json={"name": "Allowed Edit", "steps": _v1_steps()},
    )
    assert allowed_edit.status_code == 200
