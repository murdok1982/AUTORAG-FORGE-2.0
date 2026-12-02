from __future__ import annotations

import json

import pytest

from app.core.container import ServiceContainer
from app.db.repositories.indexing import IndexVersionRepository
from app.vector.store import collection_name


def _seed_doc_and_chunks(container: ServiceContainer, count: int = 2) -> str:
    with container.db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO documents(id, sha256, title, format, file_path, file_size,
                status, created_at, updated_at)
            VALUES ('doc_x','sha_x','Doc','txt','/tmp/x',10,'READY','now','now')
            """
        )
        for index in range(count):
            conn.execute(
                """
                INSERT INTO chunks(id, doc_id, version, chunk_type, char_start, char_end,
                    token_count, content_hash, parser_version, chunking_version, ordinal, content)
                VALUES (?,?,1,'text',0,10,3,?,'p','c',?,?)
                """,
                (
                    f"chk_{index}",
                    "doc_x",
                    f"h{index}",
                    index,
                    f"contenido de recuperación híbrida número {index}",
                ),
            )
    return "doc_x"


def test_fts_sync_on_insert_and_delete(container: ServiceContainer) -> None:
    _seed_doc_and_chunks(container)
    assert container.chunks.bm25("recuperación híbrida")
    with container.db.transaction() as conn:
        conn.execute("DELETE FROM chunks WHERE id='chk_0'")
    rows = container.chunks.bm25("número 0")
    assert all(row["id"] != "chk_0" for row in rows)
    assert container.db.scalar("SELECT COUNT(*) FROM chunks_fts") == 1


def test_vector_versions_are_isolated(container: ServiceContainer) -> None:
    container.vector.initialize()
    assert container.vector.available
    first = collection_name("model-a-8")
    second = collection_name("model-b-16")
    assert container.vector.ensure_collection(first, 8)
    assert container.vector.ensure_collection(second, 16)
    container.vector.upsert(
        first,
        [
            {
                "id": "chk_a",
                "vector": [1.0] * 8,
                "payload": {"chunk_id": "chk_a", "doc_id": "doc_x"},
            }
        ],
    )
    container.vector.upsert(
        second,
        [
            {
                "id": "chk_b",
                "vector": [0.5] * 16,
                "payload": {"chunk_id": "chk_b", "doc_id": "doc_x"},
            }
        ],
    )
    assert container.vector.count(first) == 1
    assert container.vector.count(second) == 1
    assert container.vector.count(collection_name("missing-32")) == 0
    container.vector.drop_collection(second)
    assert container.vector.count(second) == 0
    assert container.vector.count(first) == 1


def test_index_version_activation_and_rollback(container: ServiceContainer) -> None:
    repo = IndexVersionRepository(container.db)
    repo.ensure(kind="chunks", version="v1", collection="chunks_v1", dim=8, model="m1")
    repo.ensure(kind="chunks", version="v2", collection="chunks_v2", dim=16, model="m2")
    assert repo.active("chunks")["version"] == "v2"
    repo.activate("chunks", "v1")
    assert repo.active("chunks")["version"] == "v1"
    versions = repo.list("chunks")
    assert {item["version"] for item in versions} == {"v1", "v2"}


def test_reindex_is_idempotent(container: ServiceContainer) -> None:
    container.vector.initialize()
    collection = collection_name("reindex-8")
    assert container.vector.ensure_collection(collection, 8)
    point = {
        "id": "chk_reindex",
        "vector": [0.3] * 8,
        "payload": {"chunk_id": "chk_reindex", "doc_id": "doc_x"},
    }
    container.vector.upsert(collection, [point])
    container.vector.upsert(collection, [point])
    assert container.vector.count(collection) == 1
    updated = {**point, "vector": [0.7] * 8}
    container.vector.upsert(collection, [updated])
    assert container.vector.count(collection) == 1
    hits = container.vector.search(collection, [0.7] * 8, limit=5)
    assert [hit.chunk_id for hit in hits].count("chk_reindex") == 1


@pytest.mark.asyncio
async def test_outbox_flush_and_reconcile(container: ServiceContainer) -> None:
    from app.bootstrap import start_services

    await start_services(container)
    container.vector.initialize()
    container.vector.ensure_collection(container.collection, container.embeddings.dim)
    _seed_doc_and_chunks(container, count=3)
    container.outbox.enqueue(
        "upsert",
        container.collection,
        "chk_0",
        {
            "vector": [0.1] * container.embeddings.dim,
            "payload": {"chunk_id": "chk_0", "doc_id": "doc_x"},
        },
    )
    flushed = await container.indexing.flush()
    assert flushed["processed"] == 1
    assert container.vector.count(container.collection) == 1
    assert container.outbox.stats()["pending_total"] == 0
    container.vector.drop_collection(container.collection)
    report = await container.indexing.reconcile()
    assert report["consistent"] is False
    container.vector.ensure_collection(container.collection, container.embeddings.dim)
    for index in range(3):
        container.outbox.enqueue(
            "upsert",
            container.collection,
            f"chk_{index}",
            {
                "vector": [0.2] * container.embeddings.dim,
                "payload": {"chunk_id": f"chk_{index}", "doc_id": "doc_x"},
            },
        )
    report = await container.indexing.reconcile()
    assert report["consistent"] is True
    assert report["qdrant_chunks"] == report["sqlite_chunks"] == 3


def test_fts_rebuild_recovers_desync(container: ServiceContainer) -> None:
    import asyncio

    from app.bootstrap import start_services

    asyncio.run(start_services(container))
    _seed_doc_and_chunks(container)
    with container.db.transaction() as conn:
        conn.execute("DELETE FROM chunks_fts")
    assert container.db.scalar("SELECT COUNT(*) FROM chunks_fts") == 0
    rebuilt = container.indexing.rebuild_fts()
    assert rebuilt == 2
    assert json.dumps(container.chunks.bm25("recuperación")[:1]) != "[]"
