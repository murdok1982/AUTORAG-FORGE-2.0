from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import upload_fixture, wait_for_status


def _ingest_pdf(client: TestClient, fixtures: dict[str, Path]) -> str:
    response = upload_fixture(client, fixtures["pdf"])
    assert response.status_code == 201, response.text
    doc_id = response.json()["document"]["id"]
    wait_for_status(client, doc_id, timeout=120)
    return doc_id


def test_bm25_returns_relevant_chunk(worker_client: TestClient, fixtures: dict[str, Path]) -> None:
    doc_id = _ingest_pdf(worker_client, fixtures)
    container = worker_client.app.state.container
    rows = container.chunks.bm25("hybrid retrieval", limit=5)
    assert rows
    assert any("hybrid retrieval" in row["content"].lower() for row in rows)
    assert rows[0]["doc_id"] == doc_id


def test_vector_search_returns_neighbours(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    _ingest_pdf(worker_client, fixtures)
    container = worker_client.app.state.container

    async def search() -> list:
        vector = await container.embeddings.embed_one("knowledge graph entities")
        return container.vector.search(container.collection, vector, limit=5)

    hits = asyncio.run(search())
    assert hits
    assert any(
        "graph" in str(hit.payload.get("section", "")).lower() or hit.score > 0
        for hit in hits
    )


def test_hybrid_query_with_valid_citations(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    doc_id = _ingest_pdf(worker_client, fixtures)
    response = worker_client.post(
        "/api/v1/chat/query",
        json={
            "question": "How does hybrid retrieval combine lexical and vector search?",
            "mode": "HYBRID",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answer_engine"] in {"extractive_fallback", "ollama", "guard-no-evidence"}
    assert body["citations"], body
    assert body["retrieval"]["bm25"]
    for citation in body["citations"]:
        assert citation["valid"] is True
        assert citation["doc_id"] == doc_id
        context = worker_client.get(
            f"/api/v1/documents/{citation['doc_id']}/citations/{citation['chunk_id']}"
        )
        assert context.status_code == 200
        chunk = context.json()["chunk"]
        assert " ".join(citation["excerpt"].split()).strip("…").strip() in " ".join(
            chunk["content"].split()
        )
    conversation = worker_client.get(
        f"/api/v1/conversations/{body['conversation_id']}"
    ).json()
    assert [message["role"] for message in conversation["messages"]] == ["user", "assistant"]
    saved = worker_client.get(f"/api/v1/citations/{body['message_id']}").json()
    assert len(saved["items"]) == len(body["citations"])


def test_scope_without_documents_returns_no_evidence(worker_client: TestClient) -> None:
    response = worker_client.post(
        "/api/v1/chat/query",
        json={
            "question": "¿Qué dice el documento inexistente?",
            "mode": "SCOPED",
            "scope": {"doc_ids": ["doc_no_existe"]},
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["answer_engine"] == "guard-no-evidence"
    assert body["citations"] == []
    assert body["retrieval"]["coverage"] == 0


def test_graph_synthesis_expands_entities(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    doc_id = _ingest_pdf(worker_client, fixtures)
    container = worker_client.app.state.container
    chunks, _ = container.chunks.by_doc(doc_id, page=1, page_size=5)
    chunk = chunks[0]
    entity = container.graph.create_entity(
        name="RRF", canonical_name="rrf", entity_type="method", confidence=0.9
    )
    neighbour = container.graph.create_entity(
        name="Hybrid Retrieval",
        canonical_name="hybrid retrieval",
        entity_type="method",
        confidence=0.9,
    )
    container.graph.add_mention(
        entity_id=entity["id"],
        doc_id=doc_id,
        chunk_id=chunk["id"],
        page=chunk["page_start"],
        excerpt=chunk["content"][:100],
        confidence=0.9,
        extractor_model="test",
    )
    container.graph.add_mention(
        entity_id=neighbour["id"],
        doc_id=doc_id,
        chunk_id=chunks[1]["id"],
        page=chunks[1]["page_start"],
        excerpt=chunks[1]["content"][:100],
        confidence=0.9,
        extractor_model="test",
    )
    container.graph.add_relation(
        source_entity_id=entity["id"],
        target_entity_id=neighbour["id"],
        relation_type="dependency",
        doc_id=doc_id,
        chunk_id=chunk["id"],
        page=chunk["page_start"],
        excerpt=chunk["content"][:200],
        confidence=0.9,
        extractor_model="test",
    )
    response = worker_client.post(
        "/api/v1/chat/query",
        json={
            "question": "¿Qué relación tiene RRF con hybrid retrieval?",
            "mode": "GRAPH_SYNTHESIS",
        },
    )
    assert response.status_code == 200, response.text
    retrieval = response.json()["retrieval"]
    assert retrieval["graph_used"] is True
    assert retrieval["graph_evidence"]


def test_invalid_mode_rejected(worker_client: TestClient) -> None:
    response = worker_client.post(
        "/api/v1/chat/query", json={"question": "prueba", "mode": "MAGIC"}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_conversation_not_found(worker_client: TestClient) -> None:
    response = worker_client.post(
        "/api/v1/chat/query", json={"question": "prueba", "conversation_id": "conv_missing"}
    )
    assert response.status_code == 404
