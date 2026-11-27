"""Indexación híbrida: SQLite/FTS5 + embeddings + Qdrant con outbox."""

from __future__ import annotations

import logging
from typing import Any

from app.contracts import ChunkData
from app.core.container import ServiceContainer
from app.db.repositories.indexing import OutboxRepository
from app.vector.store import VectorStore

logger = logging.getLogger(__name__)


class IndexingService:
    def __init__(self, container: ServiceContainer) -> None:
        self.container = container
        self.db = container.db
        self.outbox: OutboxRepository = container.outbox
        self.vector: VectorStore = container.vector
        self.embeddings = container.embeddings

    async def index_chunks(
        self,
        doc: dict[str, Any],
        chunks: list[ChunkData],
        *,
        replace: bool = True,
    ) -> dict[str, Any]:
        if not chunks:
            return {"vectors": 0, "pending": 0, "reason": "sin_chunks"}
        collection = self.container.collection
        version = self.embeddings.version
        if replace:
            self.outbox.enqueue(
                "delete_doc",
                collection,
                None,
                {"doc_id": doc["id"]},
            )
        texts = [chunk.content for chunk in chunks]
        vectors: list[list[float]] = []
        embed_error: str | None = None
        try:
            vectors = await self.embeddings.embed(texts)
        except Exception as exc:
            # Sin embeddings no se pueden crear puntos; los chunks quedan en SQLite/FTS.
            embed_error = f"{type(exc).__name__}: {exc}"
            logger.warning("Embeddings fallaron, indexación diferida: %s", embed_error)
        enqueued = 0
        if vectors and len(vectors) == len(chunks):
            for chunk, vector in zip(chunks, vectors, strict=True):
                self.outbox.enqueue(
                    "upsert",
                    collection,
                    chunk.id,
                    {
                        "vector": vector,
                        "payload": {
                            "doc_id": chunk.doc_id,
                            "chunk_id": chunk.id,
                            "title": doc.get("title", ""),
                            "section": chunk.section or "",
                            "page_start": chunk.page_start,
                            "page_end": chunk.page_end,
                            "chunk_type": chunk.chunk_type,
                            "ordinal": chunk.ordinal,
                            "language": doc.get("language") or "",
                            "version": version,
                        },
                    },
                )
                enqueued += 1
        flushed = await self.flush()
        return {
            "vectors": enqueued,
            "embedding_version": version,
            "embedding_backend": self.embeddings.backend,
            "embed_error": embed_error,
            "outbox": flushed,
        }

    async def flush(self, limit: int = 500) -> dict[str, int]:
        if not self.vector.available:
            stats = self.outbox.stats()
            return {"processed": 0, "failed": 0, "pending": stats.get("pending_total", 0)}
        processed = 0
        failed = 0
        for item in self.outbox.pending(limit):
            try:
                self._apply(item)
            except Exception as exc:
                self.outbox.mark_failed(item["id"], f"{type(exc).__name__}: {exc}")
                failed += 1
                continue
            self.outbox.mark_done(item["id"])
            processed += 1
        stats = self.outbox.stats()
        return {
            "processed": processed,
            "failed": failed,
            "pending": stats.get("pending_total", 0),
        }

    def _apply(self, item: dict[str, Any]) -> None:
        payload = item["payload"]
        collection = item["collection"]
        if item["op"] == "upsert":
            points = [
                {
                    "id": item["point_id"],
                    "vector": payload["vector"],
                    "payload": payload.get("payload", {}),
                }
            ]
            self.vector.upsert(collection, points)
        elif item["op"] == "delete_doc":
            self.vector.delete_document(collection, str(payload["doc_id"]))
        elif item["op"] == "delete_points":
            self.vector.delete_points(collection, list(payload.get("ids", [])))
        else:
            raise ValueError(f"Operación de outbox desconocida: {item['op']}")

    async def delete_document(self, doc_id: str) -> None:
        self.outbox.enqueue("delete_doc", self.container.collection, None, {"doc_id": doc_id})
        await self.flush()

    def rebuild_fts(self) -> int:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM chunks_fts")
            conn.execute(
                """
                INSERT INTO chunks_fts(rowid, chunk_id, doc_id, title, content)
                SELECT rowid, id, doc_id, COALESCE(section, ''), content FROM chunks
                """
            )
            return int(conn.execute("SELECT COUNT(*) FROM chunks_fts").fetchone()[0])

    async def reconcile(self) -> dict[str, Any]:
        flushed = await self.flush()
        fts = self.rebuild_fts()
        sqlite_chunks = self.container.chunks.count()
        qdrant_chunks = self.vector.count(self.container.collection)
        outbox = self.outbox.stats()
        consistent = (
            fts == sqlite_chunks
            and outbox.get("pending_total", 0) == 0
            and (not self.vector.available or qdrant_chunks == sqlite_chunks)
        )
        return {
            "sqlite_chunks": sqlite_chunks,
            "fts_chunks": fts,
            "qdrant_chunks": qdrant_chunks,
            "outbox": outbox,
            "flush": flushed,
            "consistent": consistent,
            "vector_available": self.vector.available,
        }
