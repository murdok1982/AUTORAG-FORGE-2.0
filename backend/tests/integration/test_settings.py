from __future__ import annotations

from fastapi.testclient import TestClient


def test_get_settings_contract(worker_client: TestClient) -> None:
    response = worker_client.get("/api/v1/settings")
    assert response.status_code == 200
    body = response.json()
    assert "effective" in body
    assert body["effective"]["rag_top_k"] >= 1
    assert "limits" in body
    assert "ECO" in body["profiles"]


def test_patch_resource_profile(worker_client: TestClient) -> None:
    response = worker_client.patch("/api/v1/settings", json={"resource_profile": "ECO"})
    assert response.status_code == 200, response.text
    assert response.json()["applied"]["resource_profile"] == "ECO"
    assert worker_client.get("/api/v1/settings").json()["effective"]["resource_profile"] == "ECO"


def test_patch_model_rejected_without_ollama(worker_client: TestClient) -> None:
    response = worker_client.patch(
        "/api/v1/settings", json={"chat_model": "modelo-inexistente:1b"}
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert "Ollama" in body["error"]["message"]


def test_patch_invalid_values(worker_client: TestClient) -> None:
    response = worker_client.patch("/api/v1/settings", json={"rag_top_k": 0})
    assert response.status_code == 422
    response = worker_client.patch(
        "/api/v1/settings", json={"crosslink_threshold": 2.0}
    )
    assert response.status_code == 422


def test_settings_requires_token_when_configured(tmp_path) -> None:
    from app.main import create_app
    from tests.conftest import make_settings

    settings = make_settings(tmp_path, AUTORAG_API_TOKEN="secreto", WORKER_ENABLED=False)
    app = create_app(settings)
    with TestClient(app) as client:
        denied = client.patch("/api/v1/settings", json={"resource_profile": "ECO"})
        assert denied.status_code == 401
        allowed = client.patch(
            "/api/v1/settings",
            json={"resource_profile": "ECO"},
            headers={"X-API-Token": "secreto"},
        )
        assert allowed.status_code == 200
