import json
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
from app.models import (
    AgentVersion,
    Approval,
    Connection,
    ConnectionStatus,
    Run,
    RunStatus,
    Template,
)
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


def test_save_as_template_strips_secrets_and_workspace_data(client_and_engine) -> None:
    client, engine = client_and_engine
    token_a = make_token(str(uuid4()), "owner-a@example.com")
    ws_a = client.post("/workspaces", json={"name": "Workspace A"}, headers=_headers(token_a)).json()
    ws_a_id = ws_a["id"]
    headers_a = _headers(token_a, ws_a_id)

    conn_id = uuid4()
    secret_bearer = "super-secret-jwt-1234567890"
    secret_sk = "sk-live-secret-abcdef1234567890"
    spreadsheet_id = "1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgvE2upms"

    with Session(engine) as session:
        session.add(
            Connection(
                id=conn_id,
                workspace_id=UUID(ws_a_id),
                provider="google",
                name="Workspace A Google",
                status=ConnectionStatus.connected,
                encrypted_access_token="encrypted-access-token-secret",
                encrypted_refresh_token="encrypted-refresh-token-secret",
            )
        )
        session.commit()

    agent_resp = client.post(
        "/agents",
        headers=headers_a,
        json={
            "name": "Invoice & Webhook Automator",
            "description": "Reads sheets and posts to internal API",
            "steps": [
                {"id": "s1", "type": "trigger", "title": "Gmail trigger", "trigger_type": "gmail"},
                {
                    "id": "s2",
                    "type": "ai_task",
                    "title": "Analyze",
                    "instructions": (
                        f"Use connection {conn_id} in workspace {ws_a_id} "
                        f"with Bearer {secret_bearer} and key {secret_sk}"
                    ),
                },
                {"id": "s3", "type": "human_approval", "title": "Approve"},
                {
                    "id": "s4",
                    "type": "tool_action",
                    "title": "Append to Sheet",
                    "tool_name": "sheets_append",
                    "instructions": f"Target sheet {spreadsheet_id}",
                },
                {"id": "s5", "type": "end", "title": "Done"},
            ],
        },
    )
    assert agent_resp.status_code == 201
    agent_id = agent_resp.json()["id"]

    # Inject raw connection_id, spreadsheet_id, and secret keys directly into version workflow_json
    with Session(engine) as session:
        ver = session.exec(
            select(AgentVersion).where(AgentVersion.agent_id == UUID(agent_id))
        ).first()
        assert ver is not None
        updated_wf = json.loads(json.dumps(ver.workflow_json))
        updated_wf["steps"][3]["connection_id"] = str(conn_id)
        updated_wf["steps"][3]["spreadsheet_id"] = spreadsheet_id
        updated_wf["steps"][3]["api_key"] = "my-raw-api-key-999"
        updated_wf["steps"][3]["workspace_id"] = ws_a_id
        updated_wf["steps"][3]["headers"] = {"Authorization": f"Bearer {secret_bearer}"}
        ver.workflow_json = updated_wf
        session.add(ver)
        session.commit()

    save_resp = client.post(
        f"/agents/{agent_id}/save-as-template",
        headers=headers_a,
        json={"name": "Shared Invoice Template", "category": "Finance"},
    )
    assert save_resp.status_code == 201
    saved = save_resp.json()
    assert saved["name"] == "Shared Invoice Template"
    assert saved["required_connections"] == ["gmail", "google_sheets"]
    assert saved["risk_level"] == "medium"
    placeholder_keys = {p["key"] for p in saved["placeholders"]}
    assert "CONNECTION_ID" in placeholder_keys
    assert "SECRET_TOKEN" in placeholder_keys

    # Inspect stored Template row directly for zero secret/workspace leakage
    with Session(engine) as session:
        tpl = session.get(Template, UUID(saved["id"]))
        assert tpl is not None
        dumped = json.dumps(tpl.workflow_json)
        for sensitive in (
            ws_a_id,
            agent_id,
            str(conn_id),
            secret_bearer,
            secret_sk,
            "my-raw-api-key-999",
            spreadsheet_id,
            "encrypted-access-token-secret",
            "encrypted-refresh-token-secret",
        ):
            assert sensitive not in dumped

        step_3 = tpl.workflow_json["steps"][3]
        assert step_3["connection_id"] == "{{CONNECTION_ID}}"
        assert step_3["spreadsheet_id"] == "{{SPREADSHEET_ID}}"
        assert step_3["api_key"] == "{{SECRET_API_KEY}}"
        assert "workspace_id" not in step_3
        assert step_3["headers"]["Authorization"] == "{{SECRET_AUTHORIZATION}}"

    # Workspace B user sees the template metadata and fills placeholders on use
    token_b = make_token(str(uuid4()), "builder-b@example.com")
    ws_b = client.post("/workspaces", json={"name": "Workspace B"}, headers=_headers(token_b)).json()
    headers_b = _headers(token_b, ws_b["id"])

    list_b = client.get("/templates", headers=headers_b)
    assert list_b.status_code == 200
    assert all(
        sensitive not in json.dumps(list_b.json())
        for sensitive in (ws_a_id, agent_id, str(conn_id), secret_bearer, secret_sk, "my-raw-api-key-999")
    )

    use_resp = client.post(
        f"/templates/{saved['id']}/use",
        headers=headers_b,
        json={"placeholder_values": {"SPREADSHEET_ID": "ws-b-sheet-id", "CONNECTION_ID": "ws-b-conn"}},
    )
    assert use_resp.status_code == 201
    new_agent_id = use_resp.json()["id"]
    with Session(engine) as session:
        new_ver = session.exec(
            select(AgentVersion).where(AgentVersion.agent_id == UUID(new_agent_id))
        ).first()
        assert new_ver is not None
        assert new_ver.workflow_json["steps"][3]["spreadsheet_id"] == "ws-b-sheet-id"
        assert new_ver.workflow_json["steps"][3]["connection_id"] == "ws-b-conn"


def test_templates_show_steps_required_connections_and_risk_level(client_and_engine) -> None:
    client, _ = client_and_engine
    token = make_token(str(uuid4()), "viewer@example.com")
    ws = client.post("/workspaces", json={"name": "Ops"}, headers=_headers(token)).json()
    resp = client.get("/templates", headers=_headers(token, ws["id"]))
    assert resp.status_code == 200

    by_slug = {t["slug"]: t for t in resp.json()}
    assert {"hiring-screener", "invoice-checker", "support-triage"}.issubset(by_slug.keys())

    invoice = by_slug["invoice-checker"]
    assert len(invoice["steps"]) == 5
    assert invoice["required_connections"] == ["gmail", "google_sheets"]
    assert invoice["risk_level"] == "medium"

    support = by_slug["support-triage"]
    assert len(support["steps"]) == 5
    assert support["required_connections"] == ["gmail"]
    assert support["risk_level"] == "high"


@pytest.mark.parametrize(
    ("slug", "expected_tool"),
    [
        ("invoice-checker", "sheets_append"),
        ("support-triage", "send_email"),
    ],
)
def test_invoice_checker_and_support_triage_run_through_generic_runtime(
    client_and_engine,
    slug: str,
    expected_tool: str,
) -> None:
    client, engine = client_and_engine
    token = make_token(str(uuid4()), f"{slug}@example.com")
    ws = client.post("/workspaces", json={"name": "Runtime WS"}, headers=_headers(token)).json()
    headers = _headers(token, ws["id"])

    templates = client.get("/templates", headers=headers).json()
    tpl = next(t for t in templates if t["slug"] == slug)

    created = client.post(f"/templates/{tpl['id']}/use", headers=headers)
    assert created.status_code == 201
    agent_id = created.json()["id"]

    pub = client.post(f"/agents/{agent_id}/publish", headers=headers)
    assert pub.status_code == 200

    run_resp = client.post(
        "/runs",
        headers=headers,
        json={"agent_id": agent_id, "input": {"subject": "Test item", "body": "Sample content"}},
    )
    assert run_resp.status_code == 201
    run_id = run_resp.json()["id"]

    tool_calls: list[str] = []
    checkpointer = MemorySaver()

    def fake_model(step, state):
        return {
            "output": {"summary": f"Processed {slug}", "approved_action": expected_tool},
            "model_used": "fake-model",
            "tokens_total": 10,
            "cost_usd": 0.001,
        }

    def fake_tool(tool_name, inputs):
        tool_calls.append(tool_name)
        return {"ok": True, "tool": tool_name}

    with Session(engine) as session:
        job = claim_next_job(session, worker_id="test-worker")
        assert job is not None
        process_job(
            session,
            job,
            worker_id="test-worker",
            checkpointer=checkpointer,
            model_fn=fake_model,
            tool_fn=fake_tool,
        )
        run_obj = session.get(Run, UUID(run_id))
        assert run_obj is not None
        assert run_obj.status == RunStatus.waiting_approval

        approval = session.exec(
            select(Approval).where(Approval.run_id == UUID(run_id))
        ).first()
        assert approval is not None
        approval_id = str(approval.id)

    assert tool_calls == []

    approve_resp = client.post(
        f"/approvals/{approval_id}/approve",
        headers=headers,
        json={},
    )
    assert approve_resp.status_code == 200

    with Session(engine) as session:
        job2 = claim_next_job(session, worker_id="test-worker")
        assert job2 is not None
        process_job(
            session,
            job2,
            worker_id="test-worker",
            checkpointer=checkpointer,
            model_fn=fake_model,
            tool_fn=fake_tool,
        )
        run_obj = session.get(Run, UUID(run_id))
        assert run_obj is not None
        assert run_obj.status == RunStatus.succeeded

    assert tool_calls == [expected_tool]
