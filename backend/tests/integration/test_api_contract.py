from __future__ import annotations

from fastapi.testclient import TestClient


def test_openapi_exposed(client: TestClient) -> None:
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "AutoRAG-Forge 3.0"
    assert "/api/v1/system/health" in schema["paths"]


def test_unknown_api_route_is_uniform_404(client: TestClient) -> None:
    response = client.get("/api/v1/no-existe")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert "traceback" not in str(body).lower()


def test_unknown_resource_is_uniform_404(client: TestClient) -> None:
    response = client.get("/api/v1/documents/doc_missing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_validation_error_envelope(client: TestClient) -> None:
    response = client.patch("/api/v1/settings", json={"rag_top_k": 9999})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["details"]["fields"]


def test_health_contract(client: TestClient) -> None:
    response = client.get("/api/v1/system/health")
    body = response.json()
    assert body["status"] in {"ok", "degraded"}
    assert "database" in body["engines"]
    assert "qdrant" in body["engines"]
    assert "ollama" in body["engines"]
    assert body["embeddings"]["dim"] >= 1
    assert "resources" in body
    assert body["engines"]["ollama"]["status"] == "unavailable"


def test_dashboard_contract(client: TestClient) -> None:
    response = client.get("/api/v1/system/dashboard")
    assert response.status_code == 200
    body = response.json()
    for key in ("documents", "graph", "jobs", "chunks", "resources", "engines"):
        assert key in body
    assert body["documents"]["total"] == 0


def test_v3_endpoints_are_exposed(client: TestClient) -> None:
    paths = client.get("/api/v1/openapi.json").json()["paths"]
    assert "/api/v1/registry" in paths
    assert "/api/v1/registry/{kind}/activate" in paths
    assert "/api/v1/memory" in paths
    assert "/api/v1/memory/{memory_id}" in paths
    assert "/api/v1/entities/{entity_id}/history" in paths
