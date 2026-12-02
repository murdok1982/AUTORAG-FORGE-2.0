from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.container import ServiceContainer
from app.core.errors import ConflictError, NotFoundError, ValidationError


def test_register_is_idempotent_and_immutable(container: ServiceContainer) -> None:
    first = container.artifacts.register(
        "parser", "html", "v1", config={"format": "html"}, provenance="test"
    )
    second = container.artifacts.register(
        "parser", "html", "v1", config={"format": "html"}, provenance="test"
    )
    assert first["id"] == second["id"]
    assert first["checksum"] == second["checksum"]
    with pytest.raises(ConflictError):
        container.artifacts.register("parser", "html", "v1", config={"format": "other"})


def test_register_validates_kind_and_version(container: ServiceContainer) -> None:
    with pytest.raises(ValidationError):
        container.artifacts.register("unknown", "x", "v1")
    with pytest.raises(ValidationError):
        container.artifacts.register("parser", "  ", "v1")
    with pytest.raises(ValidationError):
        container.artifacts.register("parser", "x", "")


def test_activation_and_history(container: ServiceContainer) -> None:
    v1 = container.artifacts.register("index", "chunks", "v1", config={"dim": 8})
    v2 = container.artifacts.register("index", "chunks", "v2", config={"dim": 16})
    assert container.artifacts.active("index") is None
    result = container.artifacts.activate("index", v1["id"], reason="inicial")
    assert result["active"]["version"] == "v1"
    assert result["requires_reindex"] is False
    result = container.artifacts.activate("index", v2["id"], reason="upgrade")
    assert result["previous"]["version"] == "v1"
    assert result["requires_reindex"] is True
    assert container.artifacts.active("index")["version"] == "v2"
    history = container.artifacts.history("index")
    assert [item["version"] for item in history] == ["v2", "v1"]


def test_activate_rejects_mismatched_kind(container: ServiceContainer) -> None:
    artifact = container.artifacts.register("parser", "csv", "v1")
    with pytest.raises(ValidationError):
        container.artifacts.activate("index", artifact["id"])


def test_get_missing_artifact_raises(container: ServiceContainer) -> None:
    with pytest.raises(NotFoundError):
        container.artifacts.get("art_missing")


def test_summary_counts(container: ServiceContainer) -> None:
    container.artifacts.register("parser", "csv", "v1")
    container.artifacts.register("parser", "json", "v1")
    summary = container.artifacts.summary()
    assert summary["by_kind"]["parser"]["registered"] == 2
    assert summary["total"] >= 2


def test_registry_api_lists_seeded_artifacts(client: TestClient) -> None:
    response = client.get("/api/v1/registry")
    assert response.status_code == 200
    body = response.json()
    kinds = {item["kind"] for item in body["items"]}
    assert {"parser", "chunking", "embedding", "index"} <= kinds
    assert body["summary"]["active"]["chunking"]


def test_registry_api_register_and_activate(client: TestClient) -> None:
    first = client.post(
        "/api/v1/registry",
        json={"kind": "dataset", "name": "bench-a", "version": "v1", "config": {"cases": 3}},
    )
    assert first.status_code == 200, first.text
    artifact_id = first.json()["artifact"]["id"]
    activated = client.post(
        "/api/v1/registry/dataset/activate",
        json={"artifact_id": artifact_id, "reason": "prueba"},
    )
    assert activated.status_code == 200, activated.text
    assert activated.json()["active"]["version"] == "v1"
    active = client.get("/api/v1/registry/dataset/active").json()
    assert active["artifact"]["id"] == artifact_id
    history = client.get("/api/v1/registry/dataset/history").json()
    assert history["items"][0]["artifact_id"] == artifact_id


def test_registry_api_rejects_immutable_collision(client: TestClient) -> None:
    payload = {"kind": "benchmark", "name": "bench-x", "version": "v1", "config": {"k": 1}}
    assert client.post("/api/v1/registry", json=payload).status_code == 200
    conflicting = {**payload, "config": {"k": 2}}
    response = client.post("/api/v1/registry", json=conflicting)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"
