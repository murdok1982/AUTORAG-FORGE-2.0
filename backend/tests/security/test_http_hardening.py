from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings


def test_security_headers_present(client: TestClient) -> None:
    response = client.get("/api/v1/system/health")
    assert response.status_code == 200
    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"


def test_host_header_validation(tmp_path) -> None:
    settings = make_settings(tmp_path)
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.get("/healthz", headers={"host": "evil.example.com"})
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "INVALID_HOST"


def test_rate_limit_enforced(tmp_path) -> None:
    settings = make_settings(tmp_path, AUTORAG_RATE_LIMIT_PER_MINUTE=2)
    app = create_app(settings)
    with TestClient(app) as client:
        assert client.get("/api/v1/system/info").status_code == 200
        assert client.get("/api/v1/system/info").status_code == 200
        response = client.get("/api/v1/system/info")
        assert response.status_code == 429
        assert response.headers["retry-after"]
        assert response.json()["error"]["code"] == "RATE_LIMITED"


def test_admin_requires_token_when_configured(tmp_path) -> None:
    settings = make_settings(tmp_path, AUTORAG_API_TOKEN="token-secreto")
    app = create_app(settings)
    with TestClient(app) as client:
        denied = client.post("/api/v1/system/export-diagnostics")
        assert denied.status_code == 401
        assert denied.json()["error"]["code"] == "UNAUTHORIZED"
        allowed = client.post(
            "/api/v1/system/export-diagnostics",
            headers={"X-API-Token": "token-secreto"},
        )
        assert allowed.status_code == 200
        assert allowed.headers["content-type"] == "application/zip"


def test_cors_only_configured_origin(client: TestClient) -> None:
    response = client.get(
        "/api/v1/system/health", headers={"Origin": "http://127.0.0.1:5173"}
    )
    assert response.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
    evil = client.get(
        "/api/v1/system/health", headers={"Origin": "http://evil.example.com"}
    )
    assert "access-control-allow-origin" not in evil.headers
