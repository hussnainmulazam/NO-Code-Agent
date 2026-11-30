from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app import auth
from app.crypto import decrypt_secret
from app.db import get_session
from app.main import app
from app.models import Connection, ConnectionStatus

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
def client_fixture(monkeypatch):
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
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "466266644564-d2cal6bmtg07cqqn9jftdq33k36tulrh.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-secret")
    monkeypatch.setenv("GOOGLE_CONNECT_REDIRECT_URI", "http://localhost:8000/connections/google/callback")
    monkeypatch.setenv("FRONTEND_URL", "http://localhost:3000")
    # 32 url-safe base64-encoded bytes (Fernet key)
    monkeypatch.setenv("FERNET_KEY", "u6N_l1r9Yj8q5W9e3R2t1Y4u7I0o3P6a9S2d5F8g1H4=")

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


def test_google_connect_start_and_callback_flow(client_fixture, monkeypatch) -> None:
    client, engine = client_fixture
    token = make_token(str(uuid4()), "builder@example.com")

    # Create workspace
    ws_resp = client.post(
        "/workspaces",
        json={"name": "Production Team"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ws_resp.status_code in (200, 201)
    ws_id = ws_resp.json()["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws_id}

    # 1. Test GET /connections/google/start?service=gmail
    start_resp = client.get("/connections/google/start?service=gmail", headers=headers)
    assert start_resp.status_code == 200
    auth_url = start_resp.json().get("auth_url")
    assert auth_url is not None

    parsed = urlparse(auth_url)
    qs = parse_qs(parsed.query)

    assert qs["client_id"][0] == "466266644564-d2cal6bmtg07cqqn9jftdq33k36tulrh.apps.googleusercontent.com"
    assert qs["redirect_uri"][0] == "http://localhost:8000/connections/google/callback"
    assert "https://www.googleapis.com/auth/gmail.readonly" in qs["scope"][0]
    assert qs["access_type"][0] == "offline"
    assert qs["prompt"][0] == "consent"
    state = qs["state"][0]
    assert len(state.split(":")) == 5  # Signed HMAC state

    # 2. Mock Google Token Exchange endpoint
    def mock_post(url, data=None, timeout=None, **kwargs):
        if "oauth2.googleapis.com/token" in str(url):
            return httpx.Response(
                200,
                json={
                    "access_token": "mock-access-token-xyz",
                    "refresh_token": "mock-refresh-token-abc",
                    "expires_in": 3600,
                    "token_type": "Bearer",
                },
            )
        return httpx.Response(404)

    monkeypatch.setattr(httpx, "post", mock_post)

    # 3. Simulate callback
    cb_resp = client.get(
        f"/connections/google/callback?code=mock-google-code&state={state}",
        follow_redirects=False,
    )
    assert cb_resp.status_code == 302
    redirect_target = cb_resp.headers["location"]
    assert redirect_target == "http://localhost:3000/connections?connected=gmail"

    # 4. Check DB: refresh token must be encrypted, not plaintext
    with Session(engine) as session:
        conn = session.query(Connection).filter_by(workspace_id=UUID(ws_id), provider="gmail").first()
        assert conn is not None
        assert conn.status == ConnectionStatus.connected
        assert conn.encrypted_refresh_token is not None
        assert "mock-refresh-token-abc" not in conn.encrypted_refresh_token
        assert decrypt_secret(conn.encrypted_refresh_token) == "mock-refresh-token-abc"

    # 5. Test connection endpoint
    test_resp = client.post("/connections/gmail/test", headers=headers)
    assert test_resp.status_code == 200
    assert test_resp.json().get("ok") is True

    # 6. Disconnect endpoint
    del_resp = client.delete("/connections/gmail", headers=headers)
    assert del_resp.status_code == 200
    assert del_resp.json().get("status") == "disconnected"

    with Session(engine) as session:
        conn = session.query(Connection).filter_by(workspace_id=UUID(ws_id), provider="gmail").first()
        assert conn.status == ConnectionStatus.disconnected
        assert conn.encrypted_refresh_token is None
