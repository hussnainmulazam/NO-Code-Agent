import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver
from pydantic import BaseModel
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app import auth
from app.db import get_session
from app.main import app
from app.model_router import AllModelsFailedError, call_model_json
from app.models import Job, Run, RunStatus, UsageLedger, WorkspaceRole
from app.worker import claim_next_job, process_job
from app.workflow_schema import WorkflowDefinition, validate_workflow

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


class SampleOutput(BaseModel):
    summary: str


def _ok_response(content_obj: dict, tokens: int = 50, cost: float = 0.002) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": json.dumps(content_obj)}}],
            "usage": {"prompt_tokens": 30, "completion_tokens": 20, "total_tokens": tokens, "cost": cost},
        },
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
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("MODEL_CHAIN_AI_TASK", "model-a,model-b")
    monkeypatch.setenv("MODEL_CHAIN_PROPOSE", "model-a,model-b")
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


def test_429_and_fallback_success(db_and_client) -> None:
    engine, _client = db_and_client
    ws_id = uuid4()
    sleeps: list[float] = []
    calls: list[str] = []

    def mock_post(url, headers, payload, timeout):
        model = payload["model"]
        calls.append(model)
        if model == "model-a":
            return httpx.Response(429, text="raw-upstream-rate-limit-secret")
        return _ok_response({"summary": "Fallback worked"})

    with Session(engine) as session:
        result, used_model, tokens, cost = call_model_json(
            session=session,
            workspace_id=ws_id,
            task_type="ai_task",
            prompt="Summarize",
            output_model=SampleOutput,
            http_post_fn=mock_post,
            sleep_fn=sleeps.append,
            max_transient_retries=1,
        )
        assert result.summary == "Fallback worked"
        assert used_model == "model-b"
        assert tokens == 50
        assert cost == pytest.approx(0.002)
        assert sleeps == [0.5]
        assert calls == ["model-a", "model-a", "model-b"]

        rows = session.exec(select(UsageLedger)).all()
        assert len(rows) == 3
        assert all(
            "raw-upstream" not in (r.friendly_error or "") for r in rows
        )


def test_timeout_triggers_fallback(db_and_client) -> None:
    engine, _client = db_and_client
    ws_id = uuid4()

    def mock_post(url, headers, payload, timeout):
        if payload["model"] == "model-a":
            raise httpx.ReadTimeout("timed out")
        return _ok_response({"summary": "Recovered after timeout"})

    with Session(engine) as session:
        result, used_model, _, _ = call_model_json(
            session=session,
            workspace_id=ws_id,
            task_type="ai_task",
            prompt="Summarize",
            output_model=SampleOutput,
            http_post_fn=mock_post,
            sleep_fn=lambda _s: None,
            max_transient_retries=1,
        )
        assert result.summary == "Recovered after timeout"
        assert used_model == "model-b"


def test_invalid_json_performs_one_repair_retry(db_and_client) -> None:
    engine, _client = db_and_client
    ws_id = uuid4()
    attempts = 0

    def mock_post(url, headers, payload, timeout):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "not valid json {{"}}], "usage": {}},
            )
        return _ok_response({"summary": "Repaired JSON"})

    with Session(engine) as session:
        result, used_model, _, _ = call_model_json(
            session=session,
            workspace_id=ws_id,
            task_type="ai_task",
            prompt="Summarize",
            output_model=SampleOutput,
            http_post_fn=mock_post,
            sleep_fn=lambda _s: None,
        )
        assert result.summary == "Repaired JSON"
        assert used_model == "model-a"
        assert attempts == 2


def test_all_fail_pauses_run_in_retry_state(db_and_client) -> None:
    engine, client = db_and_client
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
    agent = client.post("/agents", json={"name": "Bot", "steps": steps}, headers=headers).json()
    client.post(f"/agents/{agent['id']}/publish", headers=headers)
    run_res = client.post("/runs", json={"agent_id": agent["id"]}, headers=headers).json()

    def always_fail_model(step, state):
        raise AllModelsFailedError("All AI models are temporarily unavailable.")

    with Session(engine) as session:
        job = claim_next_job(session, worker_id="w1")
        out_run = process_job(
            session,
            job,
            worker_id="w1",
            checkpointer=MemorySaver(),
            model_fn=always_fail_model,
        )
        assert out_run.status == RunStatus.paused_retry
        assert "unavailable" in (out_run.error_message or "").lower()


def test_propose_endpoint_returns_valid_b2_workflow(db_and_client, monkeypatch) -> None:
    _engine, client = db_and_client
    token = make_token(str(uuid4()), "owner@example.com")
    ws = client.post(
        "/workspaces",
        json={"name": "Ops"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    headers = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws["id"]}

    proposed_payload = {
        "name": "Invoice Checker",
        "steps": [
            {"id": "s1", "type": "trigger", "title": "New invoice", "trigger_type": "gmail"},
            {"id": "s2", "type": "ai_task", "title": "Extract fields", "instructions": "Extract total"},
            {"id": "s3", "type": "human_approval", "title": "Finance approval"},
            {"id": "s4", "type": "tool_action", "title": "Log to sheet", "tool_name": "sheets_append"},
            {"id": "s5", "type": "end", "title": "Done"},
        ],
    }

    monkeypatch.setattr(
        "app.model_router._default_http_post",
        lambda url, hdrs, payload, timeout: _ok_response(proposed_payload),
    )

    res = client.post(
        "/agents/propose",
        json={"prompt": "Read invoice emails, ask finance, log to sheets"},
        headers=headers,
    )
    assert res.status_code == 200
    wf = WorkflowDefinition.model_validate({"steps": res.json()["steps"]})
    assert validate_workflow(wf, actor_role=WorkspaceRole.owner) == []
