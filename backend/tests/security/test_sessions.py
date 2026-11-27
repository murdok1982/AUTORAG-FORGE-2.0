from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings

TOKEN = "token-administrativo-fuerte-123"


@pytest.fixture
def secure_client(tmp_path):
    settings = make_settings(tmp_path, AUTORAG_API_TOKEN=TOKEN)
    app = create_app(settings)
    with TestClient(app) as client:
        yield client


def login(client: TestClient, token: str = TOKEN):
    return client.post("/api/v1/session/login", json={"token": token})


def test_login_sets_httponly_strict_cookie(secure_client: TestClient) -> None:
    response = login(secure_client)
    assert response.status_code == 200
    body = response.json()
    assert body["authenticated"] is True
    assert body["csrf_token"]
    cookie = response.headers["set-cookie"]
    assert "autorag_session=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie.lower() or "samesite=strict" in cookie.lower()
    assert "Path=/" in cookie
    status = secure_client.get("/api/v1/session").json()
    assert status["authenticated"] is True


def test_login_rejects_wrong_token_and_cross_site_origin(secure_client: TestClient) -> None:
    assert login(secure_client, "incorrecto").status_code == 401
    response = secure_client.post(
        "/api/v1/session/login",
        json={"token": TOKEN},
        headers={"Origin": "https://evil.example.com"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_mutation_requires_csrf_when_using_cookie(secure_client: TestClient) -> None:
    body = login(secure_client).json()
    denied = secure_client.post("/api/v1/maintenance/reconcile")
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "FORBIDDEN"
    allowed = secure_client.post(
        "/api/v1/maintenance/reconcile",
        headers={"X-CSRF-Token": body["csrf_token"]},
    )
    assert allowed.status_code == 200


def test_api_token_header_still_works_for_cli(secure_client: TestClient) -> None:
    response = secure_client.post(
        "/api/v1/maintenance/reconcile", headers={"X-API-Token": TOKEN}
    )
    assert response.status_code == 200


def test_logout_revokes_session(secure_client: TestClient) -> None:
    body = login(secure_client).json()
    logout = secure_client.post(
        "/api/v1/session/logout", headers={"X-CSRF-Token": body["csrf_token"]}
    )
    assert logout.status_code == 200
    assert logout.json()["revoked"] is True
    assert secure_client.get("/api/v1/session").json()["authenticated"] is False


def test_rotation_invalidates_previous_csrf(secure_client: TestClient) -> None:
    body = login(secure_client).json()
    rotated = secure_client.post(
        "/api/v1/session/rotate", headers={"X-CSRF-Token": body["csrf_token"]}
    )
    assert rotated.status_code == 200
    new_csrf = rotated.json()["csrf_token"]
    assert new_csrf != body["csrf_token"]
    denied = secure_client.post(
        "/api/v1/maintenance/reconcile", headers={"X-CSRF-Token": body["csrf_token"]}
    )
    assert denied.status_code == 403
    allowed = secure_client.post(
        "/api/v1/maintenance/reconcile", headers={"X-CSRF-Token": new_csrf}
    )
    assert allowed.status_code == 200


def test_expired_session_is_rejected(secure_client: TestClient) -> None:
    body = login(secure_client).json()
    container = secure_client.app.state.container
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    container.db.execute(
        "UPDATE admin_sessions SET expires_at=? WHERE id=?",
        (past, body["session_id"]),
    )
    assert secure_client.get("/api/v1/session").json()["authenticated"] is False
    denied = secure_client.post(
        "/api/v1/maintenance/reconcile", headers={"X-CSRF-Token": body["csrf_token"]}
    )
    assert denied.status_code == 401


def test_cross_site_mutation_blocked_even_with_loopback(secure_client: TestClient) -> None:
    response = secure_client.post(
        "/api/v1/chat/query",
        json={"question": "hola mundo"},
        headers={"Origin": "https://evil.example.com"},
    )
    assert response.status_code == 403


def test_session_cookie_not_leaked_in_status(secure_client: TestClient) -> None:
    body = login(secure_client).json()
    status = secure_client.get("/api/v1/session").json()
    assert "token" not in status
    assert status["csrf_token"] is None
    assert body["csrf_token"] not in str(status)


def test_no_token_local_session_can_be_created(tmp_path) -> None:
    settings = make_settings(tmp_path)
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.post("/api/v1/session/login", json={"token": ""})
        # TestClient se identifica como loopback lógico ("testclient").
        assert response.status_code == 200
        csrf = response.json()["csrf_token"]
        assert (
            client.post(
                "/api/v1/maintenance/reconcile", headers={"X-CSRF-Token": csrf}
            ).status_code
            == 200
        )


def test_rate_limiter_metrics_endpoint(secure_client: TestClient) -> None:
    login(secure_client)
    payload = secure_client.get("/api/v1/system/security").json()
    assert payload["rate_limit"]["max_keys"] >= 1
    assert payload["sessions"]["active"] == 1
    assert payload["auth"]["token_configured"] is True
