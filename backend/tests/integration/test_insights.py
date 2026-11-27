from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import upload_fixture, wait_for_status

DOC_A = """# GraphRAG y evidencia

GraphRAG mejora la precisión del sistema porque conecta entidades relacionadas.
La recuperación híbrida combina BM25 y vectores para recuperar evidencia.
"""

DOC_B = """# GraphRAG en la práctica

GraphRAG no mejora la precisión del sistema en todos los casos.
La recuperación híbrida combina BM25 y vectores para recuperar evidencia.
"""


def _write(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def _ingest(client: TestClient, path: Path) -> str:
    response = upload_fixture(client, path)
    assert response.status_code == 201, response.text
    doc_id = response.json()["document"]["id"]
    wait_for_status(client, doc_id, timeout=120)
    return doc_id


def test_cross_analysis_detects_contradiction(
    worker_client: TestClient, tmp_path: Path
) -> None:
    doc_a = _ingest(worker_client, _write(tmp_path, "a.md", DOC_A))
    doc_b = _ingest(worker_client, _write(tmp_path, "b.md", DOC_B))
    response = worker_client.post(
        "/api/v1/insights/analyze", json={"doc_a": doc_a, "doc_b": doc_b}
    )
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert items, "el análisis debe producir insights"
    classifications = {item["classification"] for item in items}
    assert "contradicción" in classifications
    contradiction = next(item for item in items if item["classification"] == "contradicción")
    assert contradiction["evidence_a"]["chunk_id"]
    assert contradiction["evidence_b"]["chunk_id"]
    assert contradiction["evidence_a"]["doc_id"] == doc_a
    assert contradiction["evidence_b"]["doc_id"] == doc_b
    assert "no" in contradiction["claim_b"].lower()
    assert contradiction["limitations"]
    listed = worker_client.get("/api/v1/insights/contradictions").json()
    assert listed["items"]


def test_contradictions_mode_presents_both_perspectives(
    worker_client: TestClient, tmp_path: Path
) -> None:
    doc_a = _ingest(worker_client, _write(tmp_path, "a2.md", DOC_A))
    doc_b = _ingest(worker_client, _write(tmp_path, "b2.md", DOC_B))
    worker_client.post("/api/v1/insights/analyze", json={"doc_a": doc_a, "doc_b": doc_b})
    response = worker_client.post(
        "/api/v1/chat/query",
        json={"question": "¿GraphRAG mejora la precisión del sistema?", "mode": "CONTRADICTIONS"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["citations"]
    answer = body["answer"].lower()
    assert "contraste" in answer or "contradic" in answer


def test_analyze_requires_distinct_documents(worker_client: TestClient) -> None:
    response = worker_client.post(
        "/api/v1/insights/analyze", json={"doc_a": "doc_x", "doc_b": "doc_x"}
    )
    assert response.status_code == 422


def test_observability_history_records_aggregates(client) -> None:
    dashboard = client.get("/api/v1/system/dashboard")
    assert dashboard.status_code == 200
    history = client.get("/api/v1/system/history?limit=10").json()
    assert history["items"], "el dashboard debe registrar una muestra"
    sample = history["items"][0]["metrics"]
    assert "documents" in sample and "chunks" in sample
    assert "token" not in json.dumps(sample).lower()
