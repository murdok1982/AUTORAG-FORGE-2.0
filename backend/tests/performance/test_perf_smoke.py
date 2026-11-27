"""Pruebas de rendimiento con umbrales laxos y medición real."""

from __future__ import annotations

import time
import tracemalloc
from pathlib import Path

import pytest

from app.bootstrap import start_services
from app.config import Settings
from app.core.container import ServiceContainer
from app.pipeline.runner import PipelineRunner

pytestmark = pytest.mark.perf


async def _ingest_and_run(settings: Settings, pdf: Path) -> tuple[ServiceContainer, dict]:
    container = ServiceContainer(settings)
    await container.startup()
    await start_services(container)
    with pdf.open("rb") as handle:
        result = await container.ingestion.ingest_upload(handle, pdf.name)
    runner = PipelineRunner(container)
    await runner.run(result["job"]["id"])
    return container, result["document"]


@pytest.mark.asyncio
async def test_ingest_pdf_under_threshold(
    settings: Settings, fixtures: dict[str, Path]
) -> None:
    tracemalloc.start()
    started = time.perf_counter()
    container, document = await _ingest_and_run(settings, fixtures["pdf"])
    elapsed = time.perf_counter() - started
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    try:
        assert container.documents.get(document["id"])["status"] == "READY"
        assert elapsed < 120, f"ingesta demasiado lenta: {elapsed:.2f}s"
        assert peak < 800 * 1024 * 1024, f"memoria pico {peak / 1024**2:.0f} MB"
        assert container.chunks.count(document["id"]) > 0
    finally:
        await container.shutdown()


@pytest.mark.asyncio
async def test_retrieval_latency(
    settings: Settings, fixtures: dict[str, Path]
) -> None:
    container, _document = await _ingest_and_run(settings, fixtures["pdf"])
    try:
        start = time.perf_counter()
        rows = container.chunks.bm25("hybrid retrieval", limit=40)
        bm25_ms = (time.perf_counter() - start) * 1000
        assert rows
        assert bm25_ms < 200, f"BM25 {bm25_ms:.1f} ms"
        start = time.perf_counter()
        vector = await container.embeddings.embed_one("knowledge graph")
        hits = container.vector.search(container.collection, vector, limit=40)
        vector_ms = (time.perf_counter() - start) * 1000
        assert hits
        assert vector_ms < 300, f"vector {vector_ms:.1f} ms"
        start = time.perf_counter()
        answer = await container.rag.query("How does hybrid retrieval combine results?")
        query_ms = (time.perf_counter() - start) * 1000
        assert answer.citations
        assert query_ms < 3000, f"consulta RAG {query_ms:.1f} ms"
        health_start = time.perf_counter()
        await container.health()
        health_ms = (time.perf_counter() - health_start) * 1000
        assert health_ms < 3000, f"health {health_ms:.1f} ms"
    finally:
        await container.shutdown()
