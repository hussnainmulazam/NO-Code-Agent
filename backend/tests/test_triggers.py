import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app import auth
from app.db import get_session
from app.main import app
from app.models import Trigger
from app.routers.triggers import poll_due_schedules, poll_gmail_trigger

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


def sign_webhook(secret: str, ts: int, body_bytes: bytes) -> str:
    payload = f"{ts}.".encode("utf-8") + body_bytes
    return "sha256=" + hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


@pytest.fixture()
def db_and_client(monkeypatch):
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
    monkeypatch.setenv("FERNET_KEY", Fernet.generate_key().decode("utf-8"))
    monkeypatch.setattr(
        auth,
        "get_jwk_client",
        lambda _url: SimpleNamespace(
            get_signing_key_from_jwt=lambda _tok: SimpleNamespace(key=PUBLIC_KEY)
        ),
    )

    app.dependency_overrides[get_session] = override_get_session
    with TestClient(app) as test_client:
        yield engine, test_client
    app.dependency_overrides.clear()


def _setup_published_agent(client: TestClient):
    token = make_token(str(uuid4()), "owner@example.com")
    ws = client.post(
        "/workspaces",
        json={"name": "Ops"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    headers = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws["id"]}

    steps = [
        {"id": "s1", "type": "trigger", "title": "Start"},
        {"id": "s2", "type": "ai_task", "title": "Process", "instructions": "Process"},
        {"id": "s3", "type": "end", "title": "End"},
    ]
    agent = client.post("/agents", json={"name": "Trigger Bot", "steps": steps}, headers=headers).json()
    client.post(f"/agents/{agent['id']}/publish", headers=headers)
    return headers, agent["id"]


def test_webhook_hmac_rotation_bad_signature_and_replay(db_and_client) -> None:
    _engine, client = db_and_client
    headers, agent_id = _setup_published_agent(client)

    trig = client.post(
        "/triggers",
        json={"agent_id": agent_id, "trigger_type": "webhook"},
        headers=headers,
    ).json()
    trig_id = trig["id"]
    secret1 = trig["webhook_secret"]
    body = json.dumps({"candidate": "Ali"}).encode("utf-8")
    now_ts = int(datetime.now(timezone.utc).timestamp())

    # 1. Bad signature -> 401 and recorded in trigger.last_error
    bad_res = client.post(
        f"/triggers/webhook/{trig_id}",
        content=body,
        headers={
            "X-Webhook-Signature": "sha256=deadbeef",
            "X-Webhook-Timestamp": str(now_ts),
            "X-Webhook-Event-Id": "evt-1",
        },
    )
    assert bad_res.status_code == 401
    listed = client.get("/triggers", headers=headers).json()
    assert "signature" in (listed[0]["last_error"] or "").lower()

    # 2. Stale timestamp (replay attack) -> 401
    stale_ts = now_ts - 600
    stale_res = client.post(
        f"/triggers/webhook/{trig_id}",
        content=body,
        headers={
            "X-Webhook-Signature": sign_webhook(secret1, stale_ts, body),
            "X-Webhook-Timestamp": str(stale_ts),
            "X-Webhook-Event-Id": "evt-stale",
        },
    )
    assert stale_res.status_code == 401

    # 3. Valid signature -> 201 and starts run
    ok_res = client.post(
        f"/triggers/webhook/{trig_id}",
        content=body,
        headers={
            "X-Webhook-Signature": sign_webhook(secret1, now_ts, body),
            "X-Webhook-Timestamp": str(now_ts),
            "X-Webhook-Event-Id": "evt-ok-1",
        },
    )
    assert ok_res.status_code == 201
    assert ok_res.json()["deduplicated"] is False
    run_id_1 = ok_res.json()["run_id"]

    # 4. Duplicate event_id replay -> deduplicated, same run_id
    dup_res = client.post(
        f"/triggers/webhook/{trig_id}",
        content=body,
        headers={
            "X-Webhook-Signature": sign_webhook(secret1, now_ts, body),
            "X-Webhook-Timestamp": str(now_ts),
            "X-Webhook-Event-Id": "evt-ok-1",
        },
    )
    assert dup_res.status_code == 201
    assert dup_res.json()["deduplicated"] is True
    assert dup_res.json()["run_id"] == run_id_1

    # 5. Rotate secret -> old secret rejected, new secret accepted
    rot = client.post(f"/triggers/{trig_id}/rotate-secret", headers=headers).json()
    secret2 = rot["webhook_secret"]
    assert secret2 != secret1

    old_secret_res = client.post(
        f"/triggers/webhook/{trig_id}",
        content=body,
        headers={
            "X-Webhook-Signature": sign_webhook(secret1, now_ts, body),
            "X-Webhook-Timestamp": str(now_ts),
            "X-Webhook-Event-Id": "evt-ok-2",
        },
    )
    assert old_secret_res.status_code == 401

    new_secret_res = client.post(
        f"/triggers/webhook/{trig_id}",
        content=body,
        headers={
            "X-Webhook-Signature": sign_webhook(secret2, now_ts, body),
            "X-Webhook-Timestamp": str(now_ts),
            "X-Webhook-Event-Id": "evt-ok-2",
        },
    )
    assert new_secret_res.status_code == 201
    assert new_secret_res.json()["deduplicated"] is False


def test_manual_schedule_and_gmail_history_dedupe(db_and_client) -> None:
    engine, client = db_and_client
    headers, agent_id = _setup_published_agent(client)

    # Manual trigger dedupe
    m_trig = client.post(
        "/triggers",
        json={"agent_id": agent_id, "trigger_type": "manual"},
        headers=headers,
    ).json()
    f1 = client.post(
        f"/triggers/{m_trig['id']}/fire",
        json={"event_id": "manual-1"},
        headers=headers,
    ).json()
    f2 = client.post(
        f"/triggers/{m_trig['id']}/fire",
        json={"event_id": "manual-1"},
        headers=headers,
    ).json()
    assert f1["deduplicated"] is False
    assert f2["deduplicated"] is True
    assert f1["run_id"] == f2["run_id"]

    # Schedule trigger cron + dedupe
    client.post(
        "/triggers",
        json={"agent_id": agent_id, "trigger_type": "schedule", "cron_expression": "*/5 * * * *"},
        headers=headers,
    )
    dt = datetime(2026, 11, 29, 10, 15, tzinfo=timezone.utc)
    with Session(engine) as session:
        assert poll_due_schedules(session, now=dt) == 1
        assert poll_due_schedules(session, now=dt) == 0

    # Gmail history_id + label filter + dedupe
    g_trig = client.post(
        "/triggers",
        json={
            "agent_id": agent_id,
            "trigger_type": "gmail",
            "gmail_label": "CV",
            "gmail_last_history_id": "100",
        },
        headers=headers,
    ).json()

    with Session(engine) as session:
        trig_obj = session.get(Trigger, UUID(g_trig["id"]))
        started = poll_gmail_trigger(
            session,
            trig_obj,
            list_history_fn=lambda _hid: {
                "history_id": "105",
                "messages": [
                    {"id": "msg-1", "label_ids": ["INBOX", "CV"]},
                    {"id": "msg-2", "label_ids": ["INBOX"]},
                ],
            },
        )
        assert started == 1
        assert trig_obj.gmail_last_history_id == "105"

        # Polling same message again dedupes
        started_again = poll_gmail_trigger(
            session,
            trig_obj,
            list_history_fn=lambda _hid: {
                "history_id": "106",
                "messages": [{"id": "msg-1", "label_ids": ["INBOX", "CV"]}],
            },
        )
        assert started_again == 0
