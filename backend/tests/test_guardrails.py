from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver
from pydantic import BaseModel
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app import auth
from app.db import get_session
from app.guardrails import GuardrailExceededError
from app.main import app
from app.model_router import call_model_json
from app.models import Agent, Job, JobStatus, Run, RunStatus, UsageLedger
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


class DummyOut(BaseModel):
    ok: bool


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
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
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


def _setup_agent(client: TestClient):
    token = make_token(str(uuid4()), "owner@example.com")
    ws = client.post(
        "/workspaces",
        json={"name": "Ops"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    headers = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws["id"]}

    steps = [
        {"id": "s1", "type": "trigger", "title": "Start"},
        {"id": "s2", "type": "ai_task", "title": "Analyze", "instructions": "Analyze"},
        {"id": "s3", "type": "end", "title": "End"},
    ]
    agent = client.post("/agents", json={"name": "Cap Bot", "steps": steps}, headers=headers).json()
    client.post(f"/agents/{agent['id']}/publish", headers=headers)
    return headers, UUID(ws["id"]), UUID(agent["id"])


def test_workspace_and_agent_spend_caps_stop_run_before_model_call(db_and_client) -> None:
    engine, client = db_and_client
    headers, ws_id, agent_id = _setup_agent(client)

    # Set workspace cap to $1.00 and record $1.05 spend
    lim = client.put(
        "/usage/limits",
        json={"spend_cap_usd": 1.0, "max_steps_per_run": 10},
        headers=headers,
    )
    assert lim.status_code == 200

    with Session(engine) as session:
        session.add(
            UsageLedger(
                workspace_id=ws_id,
                agent_id=agent_id,
                task_type="ai_task",
                model="openrouter/free",
                total_tokens=100,
                cost_usd=1.05,
                success=True,
            )
        )
        session.commit()

    run_res = client.post("/runs", json={"agent_id": str(agent_id)}, headers=headers).json()
    model_calls = 0

    def counting_model(_step, _state):
        nonlocal model_calls
        model_calls += 1
        return {"output": {}, "model_used": "x", "tokens_total": 1, "cost_usd": 0.1}

    with Session(engine) as session:
        job = claim_next_job(session, worker_id="w1")
        out = process_job(session, job, worker_id="w1", checkpointer=MemorySaver(), model_fn=counting_model)
        assert out.status == RunStatus.failed
        assert "spend cap" in (out.error_message or "").lower()
    assert model_calls == 0

    # Raise workspace cap, set per-agent cap to $0.50 -> still blocked before model call
    client.put(
        "/usage/limits",
        json={"spend_cap_usd": 50.0, "max_steps_per_run": 10},
        headers=headers,
    )
    with Session(engine) as session:
        ag = session.get(Agent, agent_id)
        ag.spend_cap_usd = 0.50
        session.add(ag)
        session.commit()

    run2_res = client.post("/runs", json={"agent_id": str(agent_id)}, headers=headers).json()
    with Session(engine) as session:
        job2 = claim_next_job(session, worker_id="w1")
        out2 = process_job(session, job2, worker_id="w1", checkpointer=MemorySaver(), model_fn=counting_model)
        assert out2.status == RunStatus.failed
        assert "agent spend cap" in (out2.error_message or "").lower()
    assert model_calls == 0

    usage = client.get("/usage", headers=headers).json()
    assert usage["month_spend_usd"] == pytest.approx(1.05)
    assert len(usage["by_agent"]) == 1
    assert len(usage["by_model"]) == 1


def test_rate_limit_global_pause_and_kill_switch(db_and_client) -> None:
    engine, client = db_and_client
    headers, ws_id, agent_id = _setup_agent(client)

    # 1. Rate limit = 1/min -> second call blocked before HTTP
    client.put(
        "/usage/limits",
        json={"spend_cap_usd": 25.0, "max_steps_per_run": 10, "rate_limit_per_minute": 1},
        headers=headers,
    )
    with Session(engine) as session:
        session.add(
            UsageLedger(
                workspace_id=ws_id,
                task_type="ai_task",
                model="m1",
                total_tokens=10,
                cost_usd=0.0,
                success=True,
            )
        )
        session.commit()

        with pytest.raises(GuardrailExceededError, match="rate limit"):
            call_model_json(
                session=session,
                workspace_id=ws_id,
                task_type="ai_task",
                prompt="hi",
                output_model=DummyOut,
                http_post_fn=lambda *a: (_ for _ in ()).throw(AssertionError("should not call HTTP")),
            )

    # 2. Global pause & Kill switch cancels queued/running jobs
    run_res = client.post("/runs", json={"agent_id": str(agent_id)}, headers=headers).json()
    kill_res = client.post("/usage/kill", headers=headers)
    assert kill_res.status_code == 200
    assert kill_res.json()["global_paused"] is True
    assert kill_res.json()["cancelled_runs"] == 1
    assert kill_res.json()["cancelled_jobs"] == 1

    with Session(engine) as session:
        r = session.get(Run, UUID(run_res["id"]))
        assert r.status == RunStatus.cancelled
        assert claim_next_job(session, worker_id="w1") is None
