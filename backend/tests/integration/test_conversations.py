"""Contrato de conversaciones, historial y validación de citas persistidas."""

from __future__ import annotations

import hashlib

from fastapi.testclient import TestClient

from app.contracts import Citation

DOC_SHA = "a" * 64


def _seed_citation(client: TestClient, *, tamper: bool = False) -> tuple[str, str]:
    container = client.app.state.container
    doc = container.documents.create(
        sha256=DOC_SHA,
        title="Conversaciones",
        fmt="txt",
        file_path="library/sha_conv.txt",
        file_size=10,
    )
    content = "La recuperación híbrida combina BM25 con vectores densos."
    content_hash = hashlib.sha256(content.encode()).hexdigest()
    with container.db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO chunks(id, doc_id, version, chunk_type, char_start, char_end,
                token_count, content_hash, parser_version, chunking_version, ordinal, content)
            VALUES ('chk_conv',?,1,'text',0,?,6,?,'p','c',0,?)
            """,
            (doc["id"], len(content), content_hash, content),
        )
    conversation = container.chat.create_conversation("Prueba", "HYBRID")
    citation = Citation(
        citation_id="CIT-001",
        doc_id=doc["id"],
        doc_title="Conversaciones",
        chapter=None,
        page_start=1,
        page_end=1,
        chunk_id="chk_conv",
        excerpt="Fragmento manipulado" if tamper else content,
        chunk_hash=content_hash,
        doc_sha256=DOC_SHA,
        doc_version=1,
        source="txt",
    )
    message = container.chat.add_message(
        conversation["id"],
        "assistant",
        "Respuesta con evidencia [CIT-001].",
        mode="HYBRID",
        citations=[citation.to_dict()],
        meta={"claims": [], "claim_summary": {}},
    )
    container.chat.save_citations(message["id"], [citation.to_dict()])
    return conversation["id"], message["id"]


def test_conversation_list_and_detail(client: TestClient) -> None:
    conversation_id, message_id = _seed_citation(client)
    listed = client.get("/api/v1/conversations")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["id"] == conversation_id
    detail = client.get(f"/api/v1/conversations/{conversation_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["messages"][0]["id"] == message_id
    assert body["messages"][0]["meta"]["claims"] == []


def test_conversation_citations_and_validation(client: TestClient) -> None:
    conversation_id, message_id = _seed_citation(client)
    items = client.get(f"/api/v1/citations/{message_id}").json()["items"]
    assert [item["citation_id"] for item in items] == ["CIT-001"]
    validated = client.post(
        "/api/v1/citations/validate", json={"message_ids": [message_id]}
    )
    assert validated.status_code == 200
    assert validated.json()["valid"] is True
    assert validated.json()["items"][0]["valid"] is True
    assert conversation_id.startswith("conv_")


def test_conversation_rejects_tampered_stored_citation(client: TestClient) -> None:
    _, message_id = _seed_citation(client, tamper=True)
    validated = client.post(
        "/api/v1/citations/validate", json={"message_ids": [message_id]}
    )
    assert validated.status_code == 200
    assert validated.json()["valid"] is False
    assert validated.json()["items"][0]["valid"] is False


def test_validate_rejects_user_messages(client: TestClient) -> None:
    container = client.app.state.container
    conversation = container.chat.create_conversation("Prueba", "HYBRID")
    message = container.chat.add_message(conversation["id"], "user", "Hola")
    response = client.post(
        "/api/v1/citations/validate", json={"message_ids": [message["id"]]}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_missing_conversation_is_uniform_404(client: TestClient) -> None:
    response = client.get("/api/v1/conversations/conv_missing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_delete_conversation_removes_history(client: TestClient) -> None:
    conversation_id, _ = _seed_citation(client)
    deleted = client.delete(f"/api/v1/conversations/{conversation_id}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert client.get(f"/api/v1/conversations/{conversation_id}").status_code == 404
