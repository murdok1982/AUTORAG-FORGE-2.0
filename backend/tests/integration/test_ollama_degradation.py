"""AC-13: degradación real y visible cuando no hay Ollama disponible."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import upload_fixture, wait_for_status


def test_health_declares_ollama_unavailable(client: TestClient) -> None:
    body = client.get("/api/v1/system/health").json()
    assert body["status"] == "degraded"
    assert body["engines"]["ollama"]["status"] == "unavailable"
    assert body["engines"]["ollama"]["error"]
    assert body["engines"]["database"]["status"] == "ok"
    assert body["embeddings"]["fallback"] is True
    assert body["embeddings"]["backend"] == "hash"


def test_offline_degradation_answers_extractively(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    upload = upload_fixture(worker_client, fixtures["txt"])
    wait_for_status(worker_client, upload.json()["document"]["id"], timeout=120)
    response = worker_client.post(
        "/api/v1/chat/query",
        json={"question": "¿Qué es la recuperación híbrida?", "mode": "HYBRID"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["answer_engine"] == "extractive_fallback"
    assert body["model"] == "extractive-v1"
    assert body["answer"].strip()
    assert any("extractivo" in item.lower() for item in body["limitations"])
    assert any("no es una probabilidad" in item.lower() for item in body["limitations"])
    for citation in body["citations"]:
        assert citation["valid"] is True
        assert citation["excerpt"]


def test_health_never_exposes_home_paths(client: TestClient) -> None:
    raw = client.get("/api/v1/system/health").text
    assert "/home/" not in raw
    assert "OLLAMA_" not in raw
