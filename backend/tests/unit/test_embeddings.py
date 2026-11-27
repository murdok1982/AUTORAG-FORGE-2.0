from __future__ import annotations

import math

import pytest

from app.llm.ollama import OllamaClient
from app.vector.embeddings import EmbeddingEngine, HashingEmbedder, OllamaEmbedder


def test_hashing_embedder_deterministic() -> None:
    embedder = HashingEmbedder(64)
    import asyncio

    first = asyncio.run(embedder.embed(["recuperación híbrida local"]))[0]
    second = asyncio.run(embedder.embed(["recuperación híbrida local"]))[0]
    assert first == second
    assert len(first) == 64
    assert embedder.version == "hash-64-v1"
    assert embedder.is_fallback


def test_hashing_embedder_normalized_and_distinct() -> None:
    import asyncio

    embedder = HashingEmbedder(128)
    vectors = asyncio.run(
        embedder.embed(["grafos de conocimiento", "recuperación vectorial"])
    )
    for vector in vectors:
        norm = math.sqrt(sum(value * value for value in vector))
        assert norm == pytest.approx(1.0, abs=1e-6)
    similarity = sum(a * b for a, b in zip(vectors[0], vectors[1], strict=True))
    assert similarity < 0.99


@pytest.mark.asyncio
async def test_engine_falls_back_without_ollama(settings) -> None:
    client = OllamaClient(settings)
    engine = EmbeddingEngine(settings, client)
    await engine.initialize()
    assert engine.backend == "hash"
    assert engine.is_fallback
    assert engine.dim == settings.embedding_dim
    vector = await engine.embed_one("texto")
    assert len(vector) == settings.embedding_dim
    await client.close()


def test_ollama_embedder_version_and_batch(settings) -> None:
    client = OllamaClient(settings)

    async def fake_embed(texts, model=None):  # type: ignore[no-untyped-def]
        return [[0.1] * 8 for _ in texts]

    client.embed = fake_embed  # type: ignore[method-assign]
    embedder = OllamaEmbedder(client, "bge-m3", 8, batch_size=2)
    import asyncio

    vectors = asyncio.run(embedder.embed(["a", "b", "c"]))
    assert len(vectors) == 3
    assert embedder.version == "ollama-bge-m3-8"
    assert not embedder.is_fallback
