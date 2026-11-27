"""Cross-linking interdocumental mediante vecinos semánticos."""

from __future__ import annotations

import logging
from typing import Any

from app.core.container import ServiceContainer
from app.core.utils import new_id, utcnow

logger = logging.getLogger(__name__)


class CrossLinkService:
    def __init__(self, container: ServiceContainer) -> None:
        self.container = container

    async def link_document(
        self, doc: dict[str, Any], *, limit_chunks: int = 150
    ) -> dict[str, Any]:
        if not self.container.vector.available:
            return {"links": 0, "skipped": True, "reason": "vector_store_unavailable"}
        chunks, _ = self.container.chunks.by_doc(doc["id"], page=1, page_size=limit_chunks)
        if not chunks:
            return {"links": 0, "skipped": True, "reason": "sin_chunks"}
        threshold = float(
            self.container.settings_repo.get(
                "crosslink_threshold", self.container.settings.crosslink_threshold
            )
        )
        created = 0
        examined = 0
        for chunk in chunks:
            try:
                vector = await self.container.embeddings.embed_one(str(chunk["content"])[:4000])
            except Exception as exc:
                logger.info("Embedding de consulta falló en crosslink: %s", type(exc).__name__)
                continue
            hits = self.container.vector.search(
                self.container.collection, vector, limit=6
            )
            for hit in hits:
                other_doc = hit.payload.get("doc_id")
                if not other_doc or other_doc == doc["id"]:
                    continue
                examined += 1
                if hit.score < threshold:
                    continue
                left, right = sorted([chunk["id"], hit.chunk_id])
                with self.container.db.transaction() as conn:
                    exists = conn.execute(
                        "SELECT 1 FROM crosslinks WHERE chunk_a=? AND chunk_b=?",
                        (left, right),
                    ).fetchone()
                    if exists:
                        continue
                    conn.execute(
                        """
                        INSERT INTO crosslinks(id, doc_a, doc_b, chunk_a, chunk_b,
                            similarity, method, created_at) VALUES (?,?,?,?,?,?,?,?)
                        """,
                        (
                            new_id("lnk"),
                            doc["id"],
                            other_doc,
                            left,
                            right,
                            float(hit.score),
                            "vector-cosine",
                            utcnow(),
                        ),
                    )
                created += 1
        return {
            "links": created,
            "examined": examined,
            "threshold": threshold,
            "skipped": False,
        }
