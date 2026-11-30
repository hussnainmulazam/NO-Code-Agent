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


def _valid_steps():
    return [
        {"id": "s1", "type": "trigger", "title": "Email arrives", "trigger_type": "gmail"},
        {"id": "s2", "type": "ai_task", "title": "Draft reply", "instructions": "Draft a reply"},
        {"id": "s3", "type": "human_approval", "title": "Approve reply"},
        {"id": "s4", "type": "tool_action", "title": "Send email", "tool_name": "email_send"},
        {"id": "s5", "type": "wait", "title": "Wait 1m", "duration_seconds": 60},
        {"id": "s6", "type": "end", "title": "Done"},
    ]


def test_schema_discriminated_union_and_valid_workflow() -> None:
    wf = WorkflowDefinition.model_validate({"steps": _valid_steps()})
    assert validate_workflow(wf, actor_role=WorkspaceRole.builder) == []


def test_validation_requires_exactly_one_trigger() -> None:
    no_trigger = WorkflowDefinition.model_validate(
        {
            "steps": [
                {"id": "s1", "type": "ai_task", "title": "Task", "instructions": "Do it"},
                {"id": "s2", "type": "end", "title": "Done"},
            ]
        }
    )
    errs = validate_workflow(no_trigger)
    assert any(e.step_id == "s1" and "Trigger" in e.message for e in errs)

    two_triggers = WorkflowDefinition.model_validate(
        {
            "steps": [
                {"id": "t1", "type": "trigger", "title": "One"},
                {"id": "t2", "type": "trigger", "title": "Two"},
                {"id": "e1", "type": "end", "title": "Done"},
            ]
        }
    )
    errs2 = validate_workflow(two_triggers)
    assert any(e.step_id == "t2" for e in errs2)


def test_validation_rejects_cycles() -> None:
    cyclic = WorkflowDefinition.model_validate(
        {
            "steps": [
                {"id": "t1", "type": "trigger", "title": "Start", "next_step_id": "a1"},
                {"id": "a1", "type": "ai_task", "title": "Loop", "instructions": "Work", "next_step_id": "a1"},
                {"id": "e1", "type": "end", "title": "End"},
            ]
        }
    )
    errs = validate_workflow(cyclic)
    assert any(e.step_id == "a1" and "loop" in e.message.lower() for e in errs)


def test_validation_every_path_must_reach_end() -> None:
    branch_missing_end = WorkflowDefinition.model_validate(
        {
            "steps": [
                {"id": "t1", "type": "trigger", "title": "Start", "next_step_id": "c1"},
                {
                    "id": "c1",
                    "type": "condition",
                    "title": "Check",
                    "instructions": "Is urgent?",
                    "true_next_step_id": "e1",
                    "false_next_step_id": "a1",
                },
                {"id": "e1", "type": "end", "title": "End"},
                {"id": "a1", "type": "ai_task", "title": "Dead end", "instructions": "Oops"},
            ]
        }
    )
    errs = validate_workflow(branch_missing_end)
    assert any(e.step_id == "a1" and "End" in e.message for e in errs)


def test_validation_rejects_unregistered_tool() -> None:
    bad_tool = WorkflowDefinition.model_validate(
        {
            "steps": [
                {"id": "t1", "type": "trigger", "title": "Start"},
                {"id": "x1", "type": "tool_action", "title": "Bad", "tool_name": "rm_rf"},
                {"id": "e1", "type": "end", "title": "End"},
            ]
        }
    )
    errs = validate_workflow(bad_tool)
    assert any(e.step_id == "x1" and "unknown tool" in e.message.lower() for e in errs)


def test_validation_side_effect_requires_approval_unless_owner_overrides() -> None:
    no_approval = WorkflowDefinition.model_validate(
        {
            "steps": [
                {"id": "t1", "type": "trigger", "title": "Start"},
                {"id": "m1", "type": "tool_action", "title": "Send", "tool_name": "email_send"},
                {"id": "e1", "type": "end", "title": "End"},
            ]
        }
    )
    errs = validate_workflow(no_approval, actor_role=WorkspaceRole.owner)
    assert any(e.step_id == "m1" and "Human approval" in e.message for e in errs)

    override_wf = WorkflowDefinition.model_validate(
        {
            "steps": [
                {"id": "t1", "type": "trigger", "title": "Start"},
                {
                    "id": "m1",
                    "type": "tool_action",
                    "title": "Send",
                    "tool_name": "email_send",
                    "owner_override_no_approval": True,
                },
                {"id": "e1", "type": "end", "title": "End"},
            ]
        }
    )
    assert validate_workflow(override_wf, actor_role=WorkspaceRole.builder) != []
    assert validate_workflow(override_wf, actor_role=WorkspaceRole.owner) == []


def test_agent_crud_publish_immutability_pause_duplicate_soft_delete(
    client: TestClient,
) -> None:
    owner_token = make_token(str(uuid4()), "owner@example.com")
    ws = client.post(
        "/workspaces",
        json={"name": "Ops"},
        headers={"Authorization": f"Bearer {owner_token}"},
    ).json()
    headers = {
        "Authorization": f"Bearer {owner_token}",
        "X-Workspace-Id": ws["id"],
    }

    # Create draft agent
    created = client.post(
        "/agents",
        json={"name": "Support Triage", "steps": _valid_steps()},
        headers=headers,
    )
    assert created.status_code == 201
    agent_id = created.json()["id"]
    assert created.json()["status"] == "draft"

    # Publish v1
    pub = client.post(f"/agents/{agent_id}/publish", headers=headers)
    assert pub.status_code == 200
    assert pub.json()["status"] == "live"
    assert pub.json()["version_number"] == 1

    # Saving draft after publish creates immutable v2 without overwriting v1
    save2 = client.put(
        f"/agents/{agent_id}",
        json={"name": "Support Triage v2", "steps": _valid_steps()},
        headers=headers,
    )
    assert save2.status_code == 200
    versions = client.get(f"/agents/{agent_id}/versions", headers=headers).json()
    assert len(versions) == 2
    assert versions[0]["version_number"] == 2
    assert versions[0]["status"] == "draft"
    assert versions[1]["version_number"] == 1
    assert versions[1]["status"] == "published"

    # Pause & Resume
    assert client.post(f"/agents/{agent_id}/pause", headers=headers).json()["status"] == "paused"
    assert client.post(f"/agents/{agent_id}/resume", headers=headers).json()["status"] == "live"

    # Duplicate
    dup = client.post(f"/agents/{agent_id}/duplicate", headers=headers)
    assert dup.status_code == 201
    assert "(Copy)" in dup.json()["name"]

    # Soft delete removes from list
    assert client.delete(f"/agents/{agent_id}", headers=headers).status_code == 204
    listed = client.get("/agents", headers=headers).json()
    assert all(a["id"] != agent_id for a in listed)
