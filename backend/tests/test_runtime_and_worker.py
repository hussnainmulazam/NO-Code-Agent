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
from app.models import Job, JobStatus, Run, RunStatus, RunStep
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


def _create_published_agent(client: TestClient):
    token = make_token(str(uuid4()), "owner@example.com")
    ws = client.post(
        "/workspaces",
        json={"name": "Ops"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    headers = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws["id"]}

    steps = [
        {"id": "s1", "type": "trigger", "title": "Email arrives", "trigger_type": "gmail"},
        {"id": "s2", "type": "ai_task", "title": "Draft email", "instructions": "Draft reply"},
        {
            "id": "s4",
            "type": "tool_action",
            "title": "Send email",
            "tool_name": "email_send",
            "owner_override_no_approval": True,
        },
        {"id": "s5", "type": "end", "title": "Done"},
    ]
    agent = client.post(
        "/agents",
        json={"name": "Email Bot", "steps": steps},
        headers=headers,
    ).json()
    client.post(f"/agents/{agent['id']}/publish", headers=headers)
    return headers, agent["id"]


def test_idempotency_key_prevents_duplicate_run(db_and_client) -> None:
    _engine, client = db_and_client
    headers, agent_id = _create_published_agent(client)

    r1 = client.post(
        "/runs",
        json={"agent_id": agent_id, "idempotency_key": "gmail-msg-123"},
        headers=headers,
    )
    r2 = client.post(
        "/runs",
        json={"agent_id": agent_id, "idempotency_key": "gmail-msg-123"},
        headers=headers,
    )
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]
    assert r2.json()["deduplicated"] is True


def test_worker_kill_mid_run_resumes_without_duplicate_side_effect(db_and_client) -> None:
    engine, client = db_and_client
    headers, agent_id = _create_published_agent(client)

    run_res = client.post(
        "/runs",
        json={"agent_id": agent_id, "input_payload": {"from": "a@b.com"}},
        headers=headers,
    )
    run_id = UUID(run_res.json()["id"])

    side_effect_calls = 0

    def fake_model(step, state):
        return {
            "output": {"draft": "Hello!"},
            "model_used": "fake-model-v1",
            "tokens_total": 42,
            "cost_usd": 0.001,
        }

    def fake_tool(tool_name, inputs):
        nonlocal side_effect_calls
        side_effect_calls += 1
        return {"sent": True, "tool": tool_name}

    checkpointer = MemorySaver()

    class SimulatedWorkerCrash(RuntimeError):
        pass

    # Worker 1: runs s1 -> s2 -> s3 -> s4 (side effect executes once), then crashes before s5
    def crash_on_end(step):
        if step.id == "s5":
            raise SimulatedWorkerCrash("Worker killed mid-run")

    with Session(engine) as session:
        job1 = claim_next_job(session, worker_id="worker-1", lease_seconds=30)
        assert job1 is not None
        with pytest.raises(SimulatedWorkerCrash):
            # Simulate abrupt kill by forcing exception out of graph before job completion
            from app.models import AgentVersion
            from app.runtime.graph import compile_workflow_graph
            from app.workflow_schema import WorkflowDefinition

            run = session.get(Run, job1.run_id)
            ver = session.get(AgentVersion, run.agent_version_id)
            wf = WorkflowDefinition.model_validate(ver.workflow_json)
            compiled = compile_workflow_graph(
                workflow=wf,
                session=session,
                run=run,
                checkpointer=checkpointer,
                model_fn=fake_model,
                tool_fn=fake_tool,
                on_before_step=crash_on_end,
            )
            compiled.invoke(
                {"input_payload": run.input_payload, "last_output": run.input_payload, "step_count": 0},
                config={"configurable": {"thread_id": str(run.id)}},
            )

        # Simulate expired lease from dead worker-1
        job1_db = session.get(Job, job1.id)
        job1_db.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        session.add(job1_db)
        session.commit()

    assert side_effect_calls == 1

    # Worker 2: claims expired-lease job, resumes, completes s5, and does NOT repeat s4
    with Session(engine) as session:
        job2 = claim_next_job(session, worker_id="worker-2", lease_seconds=30)
        assert job2 is not None
        assert job2.attempts == 2
        final_run = process_job(
            session=session,
            job=job2,
            worker_id="worker-2",
            checkpointer=checkpointer,
            model_fn=fake_model,
            tool_fn=fake_tool,
        )
        assert final_run.status == RunStatus.succeeded
        assert final_run.cost_usd == pytest.approx(0.001)

        steps = session.exec(
            select(RunStep).where(RunStep.run_id == run_id).order_by(RunStep.step_index.asc())
        ).all()
        assert len(steps) == 4
        assert all(s.status == RunStatus.succeeded for s in steps)

    assert side_effect_calls == 1


def test_worker_retries_and_dead_letter_and_max_steps_and_cancel(db_and_client) -> None:
    engine, client = db_and_client
    headers, agent_id = _create_published_agent(client)

    # 1. Max steps exceeded -> retries -> dead_letter
    r1 = client.post(
        "/runs",
        json={"agent_id": agent_id, "max_steps": 2},
        headers=headers,
    )
    run1_id = UUID(r1.json()["id"])

    checkpointer = MemorySaver()
    with Session(engine) as session:
        job = session.exec(select(Job).where(Job.run_id == run1_id)).first()
        job.max_attempts = 2
        session.add(job)
        session.commit()

        claimed1 = claim_next_job(session, worker_id="w1")
        out1 = process_job(session, claimed1, worker_id="w1", checkpointer=checkpointer)
        assert out1.status == RunStatus.failed

        # Make available immediately for attempt 2
        claimed1.available_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        session.add(claimed1)
        session.commit()

        claimed2 = claim_next_job(session, worker_id="w1")
        out2 = process_job(session, claimed2, worker_id="w1", checkpointer=checkpointer)
        assert out2.status == RunStatus.dead_letter
        session.refresh(claimed2)
        assert claimed2.status == JobStatus.dead_letter

    # 2. Cancellation
    r2 = client.post(
        "/runs",
        json={"agent_id": agent_id},
        headers=headers,
    )
    run2_id = UUID(r2.json()["id"])
    cancel_res = client.post(f"/runs/{run2_id}/cancel", headers=headers)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"

    with Session(engine) as session:
        assert claim_next_job(session, worker_id="w1") is None
