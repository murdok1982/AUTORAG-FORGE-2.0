from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.conftest import upload_fixture, wait_for_status

FORMATS = [
    ("pdf", "pdf", "HYBRID RETRIEVAL"),
    ("epub", "epub", "biblioteca privada"),
    ("docx", "docx", "Recall"),
    ("txt", "txt", "inteligencia documental"),
    ("md", "md", "arquitectura"),
]


@pytest.mark.parametrize(("fixture_key", "fmt", "needle"), FORMATS)
def test_formats_pipeline(
    worker_client: TestClient,
    fixtures: dict[str, Path],
    fixture_key: str,
    fmt: str,
    needle: str,
) -> None:
    response = upload_fixture(worker_client, fixtures[fixture_key])
    assert response.status_code == 201, response.text
    doc_id = response.json()["document"]["id"]
    doc = wait_for_status(worker_client, doc_id, timeout=120)
    assert doc["status"] == "READY"
    assert doc["format"] == fmt
    assert doc["page_count"] >= 1
    detail = worker_client.get(f"/api/v1/documents/{doc_id}").json()
    assert detail["counts"]["chunks"] > 0
    chunks = worker_client.get(
        f"/api/v1/documents/{doc_id}/chunks?page_size=500"
    ).json()["items"]
    content = " ".join(chunk["content"] for chunk in chunks).lower()
    assert needle.lower() in content
    assert detail["document"]["sha256"]
    assert detail["document"]["parser_version"]
    assert detail["document"]["chunking_version"]
    assert detail["document"]["embedding_version"]
    stats = worker_client.get(f"/api/v1/system/integrity").json()
    assert stats["chunks_sqlite"] == stats["chunks_fts"]
    assert stats["outbox"]["pending_total"] == 0


@pytest.mark.slow
def test_scanned_pdf_ocr(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    response = upload_fixture(worker_client, fixtures["scanned"])
    assert response.status_code == 201
    doc_id = response.json()["document"]["id"]
    doc = wait_for_status(worker_client, doc_id, timeout=180)
    assert doc["status"] == "READY"
    chunks = worker_client.get(f"/api/v1/documents/{doc_id}/chunks").json()["items"]
    text = " ".join(chunk["content"] for chunk in chunks).upper()
    assert "SCANNED" in text or "OPTICAL" in text
    warnings = doc["metadata"].get("warnings", [])
    assert any("OCR" in warning for warning in warnings)
    assert doc["metadata"].get("ocr_pages") == 1


def test_markdown_preserves_structures(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    response = upload_fixture(worker_client, fixtures["md"])
    doc_id = response.json()["document"]["id"]
    wait_for_status(worker_client, doc_id)
    chunks = worker_client.get(
        f"/api/v1/documents/{doc_id}/chunks?page_size=500"
    ).json()["items"]
    types = {chunk["chunk_type"] for chunk in chunks}
    assert "table" in types
    assert "formula" in types
    assert all(chunk["content_hash"] for chunk in chunks)
