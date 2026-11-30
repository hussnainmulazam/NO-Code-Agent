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

from app import auth
from app.db import get_session
from app.main import app
from app.models import Approval, ApprovalStatus, AuditLog, Run, RunStatus
from app.routers.approvals import process_approval_deadlines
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


def _setup_workspace_and_agent(client: TestClient):
    owner_token = make_token(str(uuid4()), "owner@example.com")
    builder_token = make_token(str(uuid4()), "builder@example.com")
    approver_token = make_token(str(uuid4()), "approver@example.com")

    ws = client.post(
        "/workspaces",
        json={"name": "Ops"},
        headers={"Authorization": f"Bearer {owner_token}"},
    ).json()
    owner_headers = {"Authorization": f"Bearer {owner_token}", "X-Workspace-Id": ws["id"]}

    client.get("/me", headers={"Authorization": f"Bearer {builder_token}"})
    client.get("/me", headers={"Authorization": f"Bearer {approver_token}"})

    client.post(
        "/memberships",
        json={"email": "builder@example.com", "role": "builder"},
        headers=owner_headers,
    )
    client.post(
        "/memberships",
        json={"email": "approver@example.com", "role": "approver"},
        headers=owner_headers,
    )

    steps = [
        {"id": "s1", "type": "trigger", "title": "Email arrives", "trigger_type": "gmail"},
        {"id": "s2", "type": "ai_task", "title": "Draft reply", "instructions": "Draft email"},
        {"id": "s3", "type": "human_approval", "title": "Approve reply"},
        {"id": "s4", "type": "tool_action", "title": "Send email", "tool_name": "email_send"},
        {"id": "s5", "type": "end", "title": "Done"},
    ]
    agent = client.post(
        "/agents",
        json={"name": "Hiring Screener", "steps": steps},
        headers=owner_headers,
    ).json()
    client.post(f"/agents/{agent['id']}/publish", headers=owner_headers)

    builder_headers = {"Authorization": f"Bearer {builder_token}", "X-Workspace-Id": ws["id"]}
    approver_headers = {"Authorization": f"Bearer {approver_token}", "X-Workspace-Id": ws["id"]}
    return owner_headers, builder_headers, approver_headers, agent["id"]


def test_pause_survives_worker_restart_edit_is_used_and_double_decision_blocked(
    db_and_client,
) -> None:
    engine, client = db_and_client
    owner_h, builder_h, approver_h, agent_id = _setup_workspace_and_agent(client)

    run_res = client.post("/runs", json={"agent_id": agent_id}, headers=owner_h).json()
    run_id = UUID(run_res["id"])
    checkpointer = MemorySaver()
    sent_payloads: list[dict] = []

    def fake_model(step, state):
        return {"output": {"draft": "Original AI draft"}, "model_used": "fake", "tokens_total": 10, "cost_usd": 0.0}

    def fake_tool(tool_name, inputs):
        sent_payloads.append(inputs)
        return {"sent": True}

    # Worker 1 runs until human_approval interrupt
    with Session(engine) as session:
        job1 = claim_next_job(session, worker_id="worker-1")
        out1 = process_job(session, job1, worker_id="worker-1", checkpointer=checkpointer, model_fn=fake_model, tool_fn=fake_tool)
        assert out1.status == RunStatus.waiting_approval

    assert sent_payloads == []

    # List pending approvals
    pending = client.get("/approvals?filter=pending", headers=approver_h).json()
    assert len(pending) == 1
    approval_id = pending[0]["id"]
    assert pending[0]["content"] == "Original AI draft"

    # Wrong role (builder) cannot approve -> 403
    assert (
        client.post(f"/approvals/{approval_id}/approve", json={}, headers=builder_h).status_code
        == 403
    )

    # Approver edits then approves
    approve_res = client.post(
        f"/approvals/{approval_id}/approve",
        json={"edited_content": "Human-edited final email"},
        headers=approver_h,
    )
    assert approve_res.status_code == 200

    # Double decision blocked -> 409
    double_res = client.post(
        f"/approvals/{approval_id}/approve",
        json={},
        headers=owner_h,
    )
    assert double_res.status_code == 409

    # Worker 2 (simulating restart) resumes exact run and sends edited payload
    with Session(engine) as session:
        job2 = claim_next_job(session, worker_id="worker-2")
        assert job2 is not None
        out2 = process_job(session, job2, worker_id="worker-2", checkpointer=checkpointer, model_fn=fake_model, tool_fn=fake_tool)
        assert out2.status == RunStatus.succeeded

        audits = session.exec(select(AuditLog)).all()
        assert any(a.action == "approval.edited_and_approved" for a in audits)

    assert len(sent_payloads) == 1
    assert sent_payloads[0]["last_output"]["content"] == "Human-edited final email"


def test_reject_ends_run_cleanly_and_deadline_reminder_escalation(db_and_client) -> None:
    engine, client = db_and_client
    owner_h, _builder_h, approver_h, agent_id = _setup_workspace_and_agent(client)

    # 1. Reject path
    r1 = client.post("/runs", json={"agent_id": agent_id}, headers=owner_h).json()
    checkpointer = MemorySaver()
    tool_calls = 0

    def fake_tool(_name, _inputs):
        nonlocal tool_calls
        tool_calls += 1
        return {}

    with Session(engine) as session:
        job1 = claim_next_job(session, worker_id="w1")
        process_job(session, job1, worker_id="w1", checkpointer=checkpointer, tool_fn=fake_tool)

    pending = client.get("/approvals?filter=pending", headers=approver_h).json()
    aid = pending[0]["id"]
    rej = client.post(
        f"/approvals/{aid}/reject",
        json={"reason": "Wrong candidate"},
        headers=approver_h,
    )
    assert rej.status_code == 200
    assert tool_calls == 0

    with Session(engine) as session:
        run1 = session.get(Run, UUID(r1["id"]))
        assert run1.status == RunStatus.failed
        assert "Wrong candidate" in (run1.error_message or "")

    # 2. Timeout, reminder, and escalation
    r2 = client.post("/runs", json={"agent_id": agent_id}, headers=owner_h).json()
    with Session(engine) as session:
        job2 = claim_next_job(session, worker_id="w1")
        process_job(session, job2, worker_id="w1", checkpointer=checkpointer, tool_fn=fake_tool)

        appr = session.exec(
            select(Approval).where(Approval.run_id == UUID(r2["id"]))
        ).first()
        now = datetime.now(timezone.utc)
        appr.deadline = now + timedelta(minutes=30)
        session.add(appr)
        session.commit()

        counts1 = process_approval_deadlines(session, now=now)
        assert counts1["reminded"] == 1
        assert counts1["escalated"] == 0

        counts2 = process_approval_deadlines(session, now=now + timedelta(minutes=45))
        assert counts2["escalated"] == 1
        session.refresh(appr)
        assert appr.status == ApprovalStatus.expired
        assert appr.escalated_at is not None
