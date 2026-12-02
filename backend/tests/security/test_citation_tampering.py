from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.rag.citations import build_citations, validate_citation
from tests.conftest import upload_fixture, wait_for_status


def _ready_doc(client: TestClient, fixtures: dict[str, Path]) -> tuple[str, dict]:
    upload = upload_fixture(client, fixtures["pdf"])
    doc_id = upload.json()["document"]["id"]
    wait_for_status(client, doc_id, timeout=120)
    body = client.post(
        "/api/v1/chat/query",
        json={"question": "What does the handbook say about citations?", "mode": "HYBRID"},
    ).json()
    return doc_id, body


def test_citation_tampering_detected(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    _, body = _ready_doc(worker_client, fixtures)
    citation = body["citations"][0]
    container = worker_client.app.state.container
    chunk = container.chunks.get(citation["chunk_id"])
    doc = container.documents.get(citation["doc_id"])
    citation_obj = build_citations([{**chunk, "doc_title": doc["title"]}])[0]
    citation_obj.excerpt = "Frase inyectada que no existe en el documento."
    assert validate_citation(citation_obj, chunk, doc["title"]) is False


def test_stored_citation_tamper_fails_validation_endpoint(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    _, body = _ready_doc(worker_client, fixtures)
    container = worker_client.app.state.container
    message_id = body["message_id"]
    with container.db.transaction() as conn:
        conn.execute(
            "UPDATE citations SET excerpt='texto manipulado ajeno al documento' "
            "WHERE message_id=?",
            (message_id,),
        )
    response = worker_client.post(
        "/api/v1/citations/validate", json={"message_ids": [message_id]}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["items"]
    assert all(item["valid"] is False for item in payload["items"])
    assert payload["valid"] is False


def test_fabricated_citation_marker_is_not_attached(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    _, body = _ready_doc(worker_client, fixtures)
    from app.contracts import Citation
    from app.rag.citations import filter_cited

    citation = Citation(
        citation_id="CIT-001",
        doc_id=body["citations"][0]["doc_id"],
        doc_title=body["citations"][0]["doc_title"],
        chapter=None,
        page_start=1,
        page_end=1,
        chunk_id=body["citations"][0]["chunk_id"],
        excerpt=body["citations"][0]["excerpt"],
        valid=True,
    )
    selected, cleaned = filter_cited("Afirmación [CIT-999]", [citation], ["CIT-999"])
    assert selected == []
    assert "CIT-999" not in cleaned
    assert "cita no verificada" in cleaned
