"""Un lote de embeddings inválido no debe borrar ni escribir el índice."""

from __future__ import annotations

from typing import Any

import pytest

from app.contracts import ChunkData
from app.core.container import ServiceContainer
from app.pipeline.indexing import IndexingService


def _chunk(index: int) -> ChunkData:
    content = f"contenido de prueba {index}"
    import hashlib

    return ChunkData(
        id=f"chk_{index}",
        doc_id="doc_1",
        version=1,
        chapter_id=None,
        section=None,
        page_start=1,
        page_end=1,
        chunk_type="text",
        char_start=0,
        char_end=len(content),
        token_count=2,
        content_hash=hashlib.sha256(content.encode()).hexdigest(),
        parser_version="p1",
        chunking_version="c1",
        ordinal=index,
        content=content,
    )


@pytest.mark.asyncio
async def test_invalid_embedding_batch_leaves_outbox_empty(
    container: ServiceContainer, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    async def fake_embed(texts: list[str]) -> list[list[float]]:
        calls.extend(texts)
        return [[0.0] * container.embeddings.dim for _ in texts]

    monkeypatch.setattr(container.embeddings, "embed", fake_embed)
    service = IndexingService(container)
    doc: dict[str, Any] = {"id": "doc_1", "title": "Documento", "chunk_generation": 1}
    result = await service.index_chunks(doc, [_chunk(1), _chunk(2)])
    assert len(calls) == 2
    assert result["vectors"] == 0
    assert result["embed_error"]
    assert container.outbox.stats()["pending_total"] == 0


@pytest.mark.asyncio
async def test_wrong_vector_count_is_rejected(
    container: ServiceContainer, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.1] * container.embeddings.dim]

    monkeypatch.setattr(container.embeddings, "embed", fake_embed)
    service = IndexingService(container)
    doc: dict[str, Any] = {"id": "doc_1", "title": "Documento", "chunk_generation": 1}
    result = await service.index_chunks(doc, [_chunk(1), _chunk(2)])
    assert result["vectors"] == 0
    assert "Número de embeddings" in str(result["embed_error"])
    assert container.outbox.stats()["pending_total"] == 0
