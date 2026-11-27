"""Pruebas adversariales de aislamiento de ámbito (scope) en recuperación.

Dos corpus separados: una consulta restringida al corpus A nunca debe devolver
contenido de B, aunque BM25 falle, el vector store ignore el filtro o el
fallback léxico sea la única vía disponible.
"""

from __future__ import annotations

import hashlib

import pytest

from app.core.container import ServiceContainer
from app.rag.retrieval import ScopeFilter
from app.vector.store import VectorHit


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _seed(container: ServiceContainer) -> None:
    with container.db.transaction() as conn:
        for doc_id, sha, title in (
            ("doc_a", "sha_a", "Corpus A"),
            ("doc_b", "sha_b", "Corpus B"),
        ):
            conn.execute(
                """
                INSERT INTO documents(id, sha256, title, format, file_path, file_size,
                    status, created_at, updated_at)
                VALUES (?,?,?,'txt',?,10,'READY','2025-01-01','2025-01-01')
                """,
                (doc_id, sha, title, f"library/{doc_id}.txt"),
            )
        rows = [
            (
                "chk_a1",
                "doc_a",
                "El protocolo interno del proyecto aurora usa cifrado postcuántico.",
            ),
            ("chk_b1", "doc_b", "El protocolo secreto del proyecto aurora pertenece al corpus B."),
            ("chk_b2", "doc_b", "Documento reservado con la palabra secreto y datos externos."),
        ]
        for index, (chunk_id, doc_id, content) in enumerate(rows):
            conn.execute(
                """
                INSERT INTO chunks(id, doc_id, version, chunk_type, char_start, char_end,
                    token_count, content_hash, parser_version, chunking_version,
                    ordinal, content)
                VALUES (?,?,1,'text',0,?,'10',?,'p','c',?,?)
                """,
                (chunk_id, doc_id, len(content), _hash(content), index, content),
            )


@pytest.mark.asyncio
async def test_lexical_fallback_respects_scope(container: ServiceContainer, monkeypatch) -> None:
    _seed(container)
    from app.rag.retrieval import RetrievalService

    retrieval = RetrievalService(container)

    def no_bm25(*args, **kwargs):
        return []

    async def no_vectors(text: str):
        raise RuntimeError("embeddings caídos")

    monkeypatch.setattr(container.chunks, "bm25", no_bm25)
    monkeypatch.setattr(container.embeddings, "embed_one", no_vectors)
    result = await retrieval.retrieve(
        "secreto aurora", scope=ScopeFilter(doc_ids=["doc_a"]), use_rerank=False
    )
    assert result["chunks"] == []
    assert result["docs"] == {}
    assert result["scope_ids"] == ["doc_a"]
    assert all(chunk["doc_id"] == "doc_a" for chunk in result["chunk_map"].values())


@pytest.mark.asyncio
async def test_fallback_returns_only_authorized_chunks(
    container: ServiceContainer, monkeypatch
) -> None:
    _seed(container)
    from app.rag.retrieval import RetrievalService

    retrieval = RetrievalService(container)

    async def no_vectors(text: str):
        raise RuntimeError("embeddings caídos")

    monkeypatch.setattr(container.chunks, "bm25", lambda *a, **k: [])
    monkeypatch.setattr(container.embeddings, "embed_one", no_vectors)
    result = await retrieval.retrieve(
        "protocolo", scope=ScopeFilter(doc_ids=["doc_a"]), use_rerank=False
    )
    assert [chunk["id"] for chunk in result["chunks"]] == ["chk_a1"]
    assert all(chunk["doc_id"] == "doc_a" for chunk in result["chunks"])


def test_bm25_internal_like_fallback_respects_scope(
    container: ServiceContainer, monkeypatch
) -> None:
    _seed(container)
    original = container.db.query_all

    def flaky(sql: str, params=()):
        if "chunks_fts MATCH" in sql:
            raise RuntimeError("FTS corrupto simulado")
        return original(sql, params)

    monkeypatch.setattr(container.db, "query_all", flaky)
    rows = container.chunks.bm25("secreto", limit=10, doc_ids=["doc_a"])
    assert rows == []
    rows_b = container.chunks.bm25("secreto", limit=10, doc_ids=["doc_b"])
    assert {row["doc_id"] for row in rows_b} == {"doc_b"}


@pytest.mark.asyncio
async def test_foreign_vector_hits_are_discarded(
    container: ServiceContainer, monkeypatch
) -> None:
    _seed(container)
    from app.rag.retrieval import RetrievalService

    retrieval = RetrievalService(container)

    async def vector(text: str):
        return [0.1, 0.2, 0.3]

    monkeypatch.setattr(container.embeddings, "embed_one", vector)
    monkeypatch.setattr(container.chunks, "bm25", lambda *a, **k: [])
    monkeypatch.setattr(
        container.vector,
        "search",
        lambda *a, **k: [VectorHit(chunk_id="chk_b1", score=0.99, payload={"doc_id": "doc_b"})],
    )
    result = await retrieval.retrieve(
        "protocolo aurora", scope=ScopeFilter(doc_ids=["doc_a"]), use_rerank=False
    )
    assert result["chunks"] == []
    assert result["chunk_map"] == {}
    # Sin scope, el mismo hit sí es visible: demuestra que el filtro fue el causante.
    unrestricted = await retrieval.retrieve("protocolo aurora", use_rerank=False)
    assert unrestricted["chunks"][0]["id"] == "chk_b1"


@pytest.mark.asyncio
async def test_neighbor_expansion_cannot_escape_scope(
    container: ServiceContainer, monkeypatch
) -> None:
    _seed(container)
    from app.rag.retrieval import RetrievalService

    retrieval = RetrievalService(container)
    row_a = container.chunks.find("chk_a1")
    assert row_a is not None
    monkeypatch.setattr(container.chunks, "bm25", lambda *a, **k: [row_a])
    original = container.db.query_all
    leaked = {
        "id": "chk_b1",
        "doc_id": "doc_b",
        "ordinal": 1,
        "section": row_a.get("section"),
        "content": "contenido externo",
        "token_count": 5,
    }

    def neighbors(sql: str, params=()):
        if "ordinal BETWEEN" in sql:
            return [leaked]
        return original(sql, params)

    monkeypatch.setattr(container.db, "query_all", neighbors)
    result = await retrieval.retrieve(
        "contenido",
        scope=ScopeFilter(doc_ids=["doc_a"]),
        use_rerank=False,
        expand_neighbors=True,
    )
    assert [chunk["id"] for chunk in result["chunks"]] == ["chk_a1"]
    assert "chk_b1" not in result["chunk_map"]
    assert result["expanded"] == 0
