"""Procedencia persistida y revalidación estricta de citas históricas."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import upload_fixture, wait_for_status


def _ready_query(client: TestClient, fixtures: dict[str, Path]) -> dict:
    upload = upload_fixture(client, fixtures["txt"])
    assert upload.status_code in (200, 201)
    wait_for_status(client, upload.json()["document"]["id"], timeout=120)
    response = client.post(
        "/api/v1/chat/query",
        json={"question": "¿Qué es la recuperación híbrida?", "mode": "HYBRID"},
    )
    assert response.status_code == 200
    return response.json()


def test_citation_provenance_is_persisted(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    body = _ready_query(worker_client, fixtures)
    assert body["citations"]
    citation = body["citations"][0]
    assert citation["chunk_hash"]
    assert citation["doc_sha256"]
    assert citation["source"]
    assert body["citation_verification"][0]["valid"] is True
    assert body["citation_verification"][0]["integrity_valid"] is True

    container = worker_client.app.state.container
    stored = container.chat.citations(body["message_id"])[0]
    assert stored["chunk_hash"] == citation["chunk_hash"]
    assert stored["doc_sha256"] == citation["doc_sha256"]
    assert stored["verification"]["valid"] is True


def test_validation_endpoint_reports_rejection_reason(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    body = _ready_query(worker_client, fixtures)
    container = worker_client.app.state.container
    with container.db.transaction() as conn:
        conn.execute(
            "UPDATE citations SET excerpt='extracto ajeno al documento' WHERE message_id=?",
            (body["message_id"],),
        )
    response = worker_client.post(
        "/api/v1/citations/validate", json={"message_ids": [body["message_id"]]}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["valid"] is False
    item = payload["items"][0]
    assert item["valid"] is False
    assert item["rejection_code"] == "EXCERPT_NOT_FOUND"
    assert item["integrity_valid"] is True


def test_content_tampering_breaks_hash_integrity(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    body = _ready_query(worker_client, fixtures)
    container = worker_client.app.state.container
    chunk_id = body["citations"][0]["chunk_id"]
    with container.db.transaction() as conn:
        conn.execute(
            "UPDATE chunks SET content = content || ' contenido alterado' WHERE id=?",
            (chunk_id,),
        )
    response = worker_client.post(
        "/api/v1/citations/validate", json={"message_ids": [body["message_id"]]}
    )
    payload = response.json()
    assert payload["valid"] is False
    assert payload["items"][0]["rejection_code"] == "HASH_MISMATCH"
    assert payload["items"][0]["integrity_valid"] is False


def test_validation_enforces_conversation_scope(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    body = _ready_query(worker_client, fixtures)
    container = worker_client.app.state.container
    message = container.chat.get_message(body["message_id"])
    with container.db.transaction() as conn:
        conn.execute(
            "UPDATE conversations SET scope_json=? WHERE id=?",
            ('{"doc_ids": ["doc_outside_scope"]}', message["conversation_id"]),
        )
    response = worker_client.post(
        "/api/v1/citations/validate", json={"message_ids": [body["message_id"]]}
    )
    payload = response.json()
    assert payload["valid"] is False
    assert payload["items"][0]["rejection_code"] == "SCOPE_VIOLATION"
    assert payload["items"][0]["scope_valid"] is False
