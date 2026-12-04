"""Reprocesar un documento crea una nueva generación sin perder la anterior."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import upload_fixture, wait_for_status


def test_reprocess_increments_generation_and_archives_previous(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    upload = upload_fixture(worker_client, fixtures["txt"])
    assert upload.status_code in (200, 201)
    doc_id = upload.json()["document"]["id"]
    first = wait_for_status(worker_client, doc_id, timeout=120)
    assert int(first["chunk_generation"]) == 1

    response = worker_client.post(f"/api/v1/ingestion/{doc_id}/reprocess")
    assert response.status_code == 200
    second = wait_for_status(worker_client, doc_id, timeout=120)
    assert int(second["chunk_generation"]) == 2

    container = worker_client.app.state.container
    rows = container.db.query_all(
        "SELECT DISTINCT generation FROM chunk_history WHERE doc_id=?", (doc_id,)
    )
    assert 1 in {int(row["generation"]) for row in rows}
    active_versions = {
        int(row["version"])
        for row in container.db.query_all(
            "SELECT version FROM chunks WHERE doc_id=?", (doc_id,)
        )
    }
    assert active_versions == {2}
    assert container.chunks.count(doc_id) > 0
