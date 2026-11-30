from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app import auth, notifications
from app.db import get_session
from app.guardrails import check_guardrails_before_model_call
from app.main import app
from app.models import (
    Approval,
    Notification,
    NotificationType,
    Run,
    RunStatus,
    UsageLedger,
    Workspace,
)
from app.notifications import send_daily_digests
from app.worker import claim_next_job, process_job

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


def _setup_workspace_members_and_agent(client: TestClient):
    owner_tok = make_token(str(uuid4()), "owner@example.com")
    approver_tok = make_token(str(uuid4()), "approver@example.com")
    builder_tok = make_token(str(uuid4()), "builder@example.com")

    # Ensure profiles exist for approver & builder
    client.get("/workspaces", headers=_headers(approver_tok))
    client.get("/workspaces", headers=_headers(builder_tok))

    ws = client.post("/workspaces", json={"name": "Notify WS"}, headers=_headers(owner_tok)).json()
    ws_id = ws["id"]

    owner_h = _headers(owner_tok, ws_id)
    approver_h = _headers(approver_tok, ws_id)
    builder_h = _headers(builder_tok, ws_id)

    client.post(
        "/memberships",
        json={"email": "approver@example.com", "role": "approver"},
        headers=owner_h,
    )
    client.post(
        "/memberships",
        json={"email": "builder@example.com", "role": "builder"},
        headers=owner_h,
    )

    agent = client.post(
        "/agents",
        headers=owner_h,
        json={
            "name": "Approval Notifier Agent",
            "steps": [
                {"id": "s1", "type": "trigger", "title": "Start", "trigger_type": "manual"},
                {"id": "s2", "type": "ai_task", "title": "Draft", "instructions": "Draft email"},
                {"id": "s3", "type": "human_approval", "title": "Review draft"},
                {"id": "s4", "type": "end", "title": "Done"},
            ],
        },
    ).json()
    client.post(f"/agents/{agent['id']}/publish", headers=owner_h)
    return ws_id, agent["id"], owner_h, approver_h, builder_h


def test_approval_waiting_notifies_approvers_in_app_and_email_no_content_in_subject(
    client_and_engine, monkeypatch
) -> None:
    client, engine = client_and_engine
    sent_emails: list[tuple[str, str, str]] = []

    def fake_email_sender(to_email: str, subject: str, body: str) -> bool:
        sent_emails.append((to_email, subject, body))
        return True

    monkeypatch.setattr(notifications, "default_email_sender", fake_email_sender)

    ws_id, agent_id, owner_h, approver_h, builder_h = _setup_workspace_members_and_agent(client)
    run = client.post("/runs", json={"agent_id": agent_id}, headers=owner_h).json()
    run_id = UUID(run["id"])

    secret_message = "CONFIDENTIAL_SALARY_OFFER_TEXT"
    checkpointer = MemorySaver()

    def fake_model(step, state):
        return {
            "output": {"draft": secret_message},
            "model_used": "fake",
            "tokens_total": 10,
            "cost_usd": 0.0,
        }

    with Session(engine) as session:
        job = claim_next_job(session, worker_id="w1")
        assert job is not None
        process_job(session, job, worker_id="w1", checkpointer=checkpointer, model_fn=fake_model)
        appr = session.exec(select(Approval).where(Approval.run_id == run_id)).first()
        assert appr is not None
        approval_id = str(appr.id)

    # Owner and approver received in-app notifications linking straight to the approval
    approver_notifs = client.get("/notifications", headers=approver_h).json()
    assert approver_notifs["unread_count"] == 1
    item = approver_notifs["items"][0]
    assert item["type"] == "approval_waiting"
    assert item["link_url"] == f"/approvals?approvalId={approval_id}"
    assert secret_message not in item["title"]

    # Builder was not notified for approval_waiting
    builder_notifs = client.get("/notifications", headers=builder_h).json()
    assert builder_notifs["unread_count"] == 0

    # Emails sent to owner & approver with zero message content in subject
    recipients = {to for to, _, _ in sent_emails}
    assert {"owner@example.com", "approver@example.com"}.issubset(recipients)
    for _, subject, body in sent_emails:
        assert secret_message not in subject
        assert f"/approvals?approvalId={approval_id}" in body

    # Mark single notification read
    read_resp = client.post(f"/notifications/{item['id']}/read", headers=approver_h)
    assert read_resp.status_code == 200
    assert read_resp.json()["read"] is True
    assert client.get("/notifications", headers=approver_h).json()["unread_count"] == 0


def test_user_notification_preferences_control_delivery(client_and_engine, monkeypatch) -> None:
    client, engine = client_and_engine
    sent_emails: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        notifications,
        "default_email_sender",
        lambda to, subj, body: sent_emails.append((to, subj, body)) or True,
    )

    _, agent_id, owner_h, approver_h, _ = _setup_workspace_members_and_agent(client)

    # Approver turns off in-app and email approval notifications
    upd = client.put(
        "/notifications/preferences",
        headers=approver_h,
        json={"in_app_approvals": False, "email_approvals": False},
    )
    assert upd.status_code == 200
    assert upd.json()["in_app_approvals"] is False
    assert upd.json()["email_approvals"] is False

    # Owner's preferences remain enabled
    assert client.get("/notifications/preferences", headers=owner_h).json()["in_app_approvals"] is True

    client.post("/runs", json={"agent_id": agent_id}, headers=owner_h)
    with Session(engine) as session:
        job = claim_next_job(session, worker_id="w1")
        assert job is not None
        process_job(
            session,
            job,
            worker_id="w1",
            checkpointer=MemorySaver(),
            model_fn=lambda s, st: {"output": {"draft": "hi"}, "model_used": "f", "tokens_total": 1, "cost_usd": 0.0},
        )

    assert client.get("/notifications", headers=approver_h).json()["unread_count"] == 0
    assert client.get("/notifications", headers=owner_h).json()["unread_count"] == 1
    assert all(to != "approver@example.com" for to, _, _ in sent_emails)


def test_daily_digest_run_failed_and_spend_cap_close_alerts(client_and_engine, monkeypatch) -> None:
    client, engine = client_and_engine
    sent_emails: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        notifications,
        "default_email_sender",
        lambda to, subj, body: sent_emails.append((to, subj, body)) or True,
    )

    ws_id, agent_id, owner_h, approver_h, _ = _setup_workspace_members_and_agent(client)

    # 1. Create a run that pauses for approval, then trigger daily digest
    run1 = client.post("/runs", json={"agent_id": agent_id}, headers=owner_h).json()
    with Session(engine) as session:
        job1 = claim_next_job(session, worker_id="w1")
        assert job1 is not None
        process_job(
            session,
            job1,
            worker_id="w1",
            checkpointer=MemorySaver(),
            model_fn=lambda s, st: {"output": {"draft": "SECRET_DIGEST_BODY"}, "model_used": "f", "tokens_total": 1, "cost_usd": 0.0},
        )

    digest_resp = client.post("/notifications/digest/run", headers=owner_h)
    assert digest_resp.status_code == 200
    assert digest_resp.json()["sent_count"] >= 2

    approver_items = client.get("/notifications", headers=approver_h).json()["items"]
    digest_items = [i for i in approver_items if i["type"] == "daily_digest"]
    assert len(digest_items) == 1
    assert digest_items[0]["link_url"] == "/approvals"
    assert any("Daily digest" in subj and "SECRET_DIGEST_BODY" not in subj for _, subj, _ in sent_emails)

    # 2. Failing run creates run_failed notification linking straight to /runs/{id}
    run2 = client.post("/runs", json={"agent_id": agent_id}, headers=owner_h).json()
    run2_id = run2["id"]
    with Session(engine) as session:
        job2 = claim_next_job(session, worker_id="w1")
        assert job2 is not None

        def boom_model(step, state):
            raise RuntimeError("Upstream provider error")

        out2 = process_job(
            session,
            job2,
            worker_id="w1",
            checkpointer=MemorySaver(),
            model_fn=boom_model,
        )
        assert out2.status == RunStatus.failed

    owner_items = client.get("/notifications", headers=owner_h).json()["items"]
    failed_items = [i for i in owner_items if i["type"] == "run_failed"]
    assert len(failed_items) == 1
    assert failed_items[0]["link_url"] == f"/runs/{run2_id}"

    # 3. Spend >= 80% of workspace spend cap triggers spend_cap_close alert linking to /usage
    with Session(engine) as session:
        ws = session.get(Workspace, UUID(ws_id))
        assert ws is not None
        ws.spend_cap_usd = 10.0
        session.add(ws)
        session.add(
            UsageLedger(
                workspace_id=UUID(ws_id),
                agent_id=UUID(agent_id),
                run_id=UUID(run1["id"]),
                task_type="draft",
                model="test-model",
                prompt_tokens=100,
                completion_tokens=50,
                total_tokens=150,
                cost_usd=8.5,
            )
        )
        session.commit()
        check_guardrails_before_model_call(session, UUID(ws_id), UUID(agent_id))
        # Second call while unread should not duplicate alert
        check_guardrails_before_model_call(session, UUID(ws_id), UUID(agent_id))

    owner_items_after = client.get("/notifications", headers=owner_h).json()["items"]
    cap_items = [i for i in owner_items_after if i["type"] == "spend_cap_close"]
    assert len(cap_items) == 1
    assert cap_items[0]["link_url"] == "/usage"
