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
from app.models import Run, RunStatus, RunStep, UsageLedger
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


def test_run_search_by_agent_status_date_and_step_output(client_and_engine) -> None:
    client, engine = client_and_engine
    token = make_token(str(uuid4()), "search@example.com")
    ws = client.post("/workspaces", json={"name": "Search WS"}, headers=_headers(token)).json()
    headers = _headers(token, ws["id"])

    def _make_agent(name: str) -> str:
        res = client.post(
            "/agents",
            headers=headers,
            json={
                "name": name,
                "steps": [
                    {"id": "s1", "type": "trigger", "title": "Start", "trigger_type": "manual"},
                    {"id": "s2", "type": "ai_task", "title": "Process", "instructions": "Do work"},
                    {"id": "s3", "type": "end", "title": "Done"},
                ],
            },
        ).json()
        client.post(f"/agents/{res['id']}/publish", headers=headers)
        return res["id"]

    agent_a = _make_agent("Invoice Bot")
    agent_b = _make_agent("Support Bot")

    run_a = client.post("/runs", json={"agent_id": agent_a}, headers=headers).json()["id"]
    run_b = client.post("/runs", json={"agent_id": agent_b}, headers=headers).json()["id"]

    with Session(engine) as session:
        j1 = claim_next_job(session, worker_id="w1")
        assert j1 is not None
        process_job(
            session,
            j1,
            worker_id="w1",
            checkpointer=MemorySaver(),
            model_fn=lambda s, st: {
                "output": {"note": "INV-9981 processed"},
                "model_used": "fake",
                "tokens_total": 5,
                "cost_usd": 0.01,
            },
        )
        j2 = claim_next_job(session, worker_id="w1")
        assert j2 is not None
        process_job(
            session,
            j2,
            worker_id="w1",
            checkpointer=MemorySaver(),
            model_fn=lambda s, st: (_ for _ in ()).throw(RuntimeError("VIP escalation failure")),
        )

    # Search by agent_id
    by_agent = client.get("/runs", params={"agent_id": agent_a}, headers=headers).json()
    assert [r["id"] for r in by_agent] == [run_a]

    # Search by status
    failed = client.get("/runs", params={"status": "failed"}, headers=headers).json()
    assert [r["id"] for r in failed] == [run_b]
    succeeded = client.get("/runs", params={"status": "succeeded"}, headers=headers).json()
    assert [r["id"] for r in succeeded] == [run_a]

    # Search by text in step output
    by_output = client.get("/runs", params={"q": "INV-9981"}, headers=headers).json()
    assert [r["id"] for r in by_output] == [run_a]

    # Search by date range
    today = datetime.now(timezone.utc).date().isoformat()
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).date().isoformat()
    by_date = client.get(
        "/runs",
        params={"date_from": today, "date_to": today},
        headers=headers,
    ).json()
    assert {r["id"] for r in by_date} == {run_a, run_b}

    empty_future = client.get(
        "/runs",
        params={"date_from": tomorrow, "date_to": tomorrow},
        headers=headers,
    ).json()
    assert empty_future == []


def test_replay_dry_run_never_sends_write_or_external_tools(client_and_engine) -> None:
    client, engine = client_and_engine
    token = make_token(str(uuid4()), "dryrun@example.com")
    ws = client.post("/workspaces", json={"name": "DryRun WS"}, headers=_headers(token)).json()
    headers = _headers(token, ws["id"])

    agent = client.post(
        "/agents",
        headers=headers,
        json={
            "name": "Multi-Tool Agent",
            "steps": [
                {"id": "s1", "type": "trigger", "title": "Start", "trigger_type": "manual"},
                {"id": "s2", "type": "tool_action", "title": "Read Gmail", "tool_name": "gmail_read"},
                {
                    "id": "s3",
                    "type": "tool_action",
                    "title": "Append Sheet",
                    "tool_name": "sheets_append",
                    "owner_override_no_approval": True,
                },
                {
                    "id": "s4",
                    "type": "tool_action",
                    "title": "Send Email",
                    "tool_name": "send_email",
                    "owner_override_no_approval": True,
                },
                {"id": "s5", "type": "end", "title": "Done"},
            ],
        },
    ).json()
    client.post(f"/agents/{agent['id']}/publish", headers=headers)

    orig_run = client.post(
        "/runs",
        headers=headers,
        json={"agent_id": agent["id"], "input_payload": {"customer": "acme"}},
    ).json()
    orig_run_id = orig_run["id"]

    # Cannot replay an unfinished run
    assert client.post(f"/runs/{orig_run_id}/replay", headers=headers).status_code == 409

    live_tool_calls: list[str] = []
    with Session(engine) as session:
        job = claim_next_job(session, worker_id="w1")
        assert job is not None
        out = process_job(
            session,
            job,
            worker_id="w1",
            checkpointer=MemorySaver(),
            tool_fn=lambda name, inp: live_tool_calls.append(name) or {"sent": True},
        )
        assert out.status == RunStatus.succeeded

    assert live_tool_calls == ["gmail_read", "sheets_append", "send_email"]

    # Replay finished run in safe dry-run mode
    replay_resp = client.post(f"/runs/{orig_run_id}/replay", headers=headers)
    assert replay_resp.status_code == 201
    replay_data = replay_resp.json()
    assert replay_data["dry_run"] is True
    replay_id = replay_data["id"]

    dry_tool_calls: list[str] = []
    with Session(engine) as session:
        job2 = claim_next_job(session, worker_id="w1")
        assert job2 is not None
        out2 = process_job(
            session,
            job2,
            worker_id="w1",
            checkpointer=MemorySaver(),
            tool_fn=lambda name, inp: dry_tool_calls.append(name) or {"read": True},
        )
        assert out2.status == RunStatus.succeeded

        steps = session.exec(
            select(RunStep).where(RunStep.run_id == UUID(replay_id)).order_by(RunStep.step_index.asc())
        ).all()
        by_step_id = {s.step_id: s for s in steps}
        assert by_step_id["s3"].outputs["simulated"] is True
        assert by_step_id["s3"].outputs["dry_run"] is True
        assert by_step_id["s4"].outputs["simulated"] is True
        assert by_step_id["s4"].outputs["dry_run"] is True

    # Write (sheets_append) and external (send_email) tools were NEVER invoked
    assert dry_tool_calls == ["gmail_read"]

    detail = client.get(f"/runs/{replay_id}", headers=headers).json()
    assert detail["dry_run"] is True
    assert detail["replayed_from"] == orig_run_id


def test_usage_cost_and_success_rate_per_agent(client_and_engine) -> None:
    client, engine = client_and_engine
    token = make_token(str(uuid4()), "metrics@example.com")
    ws = client.post("/workspaces", json={"name": "Metrics WS"}, headers=_headers(token)).json()
    ws_id = ws["id"]
    headers = _headers(token, ws_id)

    def _create_live_agent(name: str) -> str:
        res = client.post(
            "/agents",
            headers=headers,
            json={
                "name": name,
                "steps": [
                    {"id": "s1", "type": "trigger", "title": "Start", "trigger_type": "manual"},
                    {"id": "s2", "type": "end", "title": "Done"},
                ],
            },
        ).json()
        client.post(f"/agents/{res['id']}/publish", headers=headers)
        return res["id"]

    agent_a = _create_live_agent("Agent Alpha")
    agent_b = _create_live_agent("Agent Beta")

    r1 = client.post("/runs", json={"agent_id": agent_a}, headers=headers).json()["id"]
    r2 = client.post("/runs", json={"agent_id": agent_a}, headers=headers).json()["id"]
    r3 = client.post("/runs", json={"agent_id": agent_a}, headers=headers).json()["id"]
    r4 = client.post("/runs", json={"agent_id": agent_b}, headers=headers).json()["id"]

    with Session(engine) as session:
        for rid, status in [
            (r1, RunStatus.succeeded),
            (r2, RunStatus.succeeded),
            (r3, RunStatus.failed),
            (r4, RunStatus.succeeded),
        ]:
            run_obj = session.get(Run, UUID(rid))
            assert run_obj is not None
            run_obj.status = status
            session.add(run_obj)

        session.add(
            UsageLedger(
                workspace_id=UUID(ws_id),
                agent_id=UUID(agent_a),
                run_id=UUID(r1),
                task_type="draft",
                model="gpt-4o-mini",
                prompt_tokens=100,
                completion_tokens=50,
                total_tokens=150,
                cost_usd=1.25,
            )
        )
        session.add(
            UsageLedger(
                workspace_id=UUID(ws_id),
                agent_id=UUID(agent_b),
                run_id=UUID(r4),
                task_type="draft",
                model="gpt-4o-mini",
                prompt_tokens=40,
                completion_tokens=10,
                total_tokens=50,
                cost_usd=0.5,
            )
        )
        session.commit()

    usage = client.get("/usage", headers=headers).json()
    by_name = {item["name"]: item for item in usage["by_agent"]}
    assert by_name["Agent Alpha"]["spend_usd"] == 1.25
    assert by_name["Agent Alpha"]["total_runs"] == 3
    assert by_name["Agent Alpha"]["succeeded_runs"] == 2
    assert by_name["Agent Alpha"]["failed_runs"] == 1
    assert by_name["Agent Alpha"]["success_rate"] == 66.7

    assert by_name["Agent Beta"]["spend_usd"] == 0.5
    assert by_name["Agent Beta"]["total_runs"] == 1
    assert by_name["Agent Beta"]["succeeded_runs"] == 1
    assert by_name["Agent Beta"]["success_rate"] == 100.0
