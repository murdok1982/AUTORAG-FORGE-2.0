"""Recuperación híbrida: BM25 + vectorial + RRF + reranking local."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from app.core.container import ServiceContainer

logger = logging.getLogger(__name__)


def reciprocal_rank_fusion(
    rankings: list[list[str]], *, k: int = 60, limit: int | None = None
) -> list[tuple[str, float]]:
    """Fusiona listas ordenadas de IDs con Reciprocal Rank Fusion determinista."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    return ordered[:limit] if limit else ordered


@dataclass
class ScopeFilter:
    doc_ids: list[str] = field(default_factory=list)
    authors: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    date_from: str | None = None
    date_to: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ScopeFilter:
        if not data:
            return cls()
        return cls(
            doc_ids=[str(value) for value in data.get("doc_ids", [])][:50],
            authors=[str(value) for value in data.get("authors", [])][:20],
            categories=[str(value) for value in data.get("categories", [])][:20],
            date_from=str(data["date_from"]) if data.get("date_from") else None,
            date_to=str(data["date_to"]) if data.get("date_to") else None,
        )

    @property
    def active(self) -> bool:
        return bool(
            self.doc_ids
            or self.authors
            or self.categories
            or self.date_from
            or self.date_to
        )


class RetrievalService:
    def __init__(self, container: ServiceContainer) -> None:
        self.container = container

    def resolve_scope(self, scope: ScopeFilter | None) -> list[str] | None:
        if scope is None or not scope.active:
            return None
        document_ids: set[str] = set()
        clauses: list[str] = []
        params: list[Any] = []
        if scope.doc_ids:
            placeholders = ",".join("?" for _ in scope.doc_ids)
            clauses.append(f"id IN ({placeholders})")
            params.extend(scope.doc_ids)
        if scope.authors:
            placeholders = ",".join("?" for _ in scope.authors)
            clauses.append(f"author IN ({placeholders})")
            params.extend(scope.authors)
        if scope.categories:
            placeholders = ",".join("?" for _ in scope.categories)
            clauses.append(f"category IN ({placeholders})")
            params.extend(scope.categories)
        if scope.date_from:
            clauses.append("COALESCE(published_at, created_at) >= ?")
            params.append(scope.date_from)
        if scope.date_to:
            clauses.append("COALESCE(published_at, created_at) <= ?")
            params.append(scope.date_to)
        if not clauses:
            return None
        rows = self.container.db.query_all(
            f"SELECT id FROM documents WHERE {' AND '.join(clauses)}", tuple(params)
        )
        document_ids.update(row["id"] for row in rows)
        return sorted(document_ids)

    async def retrieve(
        self,
        question: str,
        *,
        top_k: int | None = None,
        candidates: int | None = None,
        scope: ScopeFilter | None = None,
        use_rerank: bool = True,
    ) -> dict[str, Any]:
        settings = self.container.settings
        top_k = top_k or int(
            self.container.settings_repo.get("rag_top_k", settings.rag_top_k)
        )
        candidates = candidates or max(settings.rag_candidates, top_k * 4)
        scope_ids = self.resolve_scope(scope)
        if scope_ids is not None and not scope_ids:
            return self._empty_result(
                top_k, candidates, scope_ids, "El alcance seleccionado no contiene documentos"
            )
        warnings: list[str] = []
        bm25_rows = self.container.chunks.bm25(
            question, limit=candidates, doc_ids=scope_ids
        )
        bm25_ids = [row["id"] for row in bm25_rows]
        vector_ids: list[str] = []
        vector_scores: dict[str, float] = {}
        try:
            query_vector = await self.container.embeddings.embed_one(question[:4000])
            hits = self.container.vector.search(
                self.container.collection,
                query_vector,
                limit=candidates,
                doc_ids=scope_ids,
            )
            vector_ids = [hit.chunk_id for hit in hits]
            vector_scores = {hit.chunk_id: hit.score for hit in hits}
        except Exception as exc:
            warnings.append(f"Búsqueda vectorial no disponible: {type(exc).__name__}")
        fused = reciprocal_rank_fusion(
            [bm25_ids, vector_ids], k=settings.rag_rrf_k, limit=candidates
        )
        chunk_ids = [chunk_id for chunk_id, _ in fused]
        chunk_map = self.container.chunks.by_ids(chunk_ids)
        fused = [(chunk_id, score) for chunk_id, score in fused if chunk_id in chunk_map]
        if not chunk_map and question.strip():
            # Fallback léxico tolerante si FTS5 no devuelve nada.
            like = f"%{question[:80]}%"
            rows = self.container.db.query_all(
                "SELECT * FROM chunks WHERE content LIKE ? LIMIT ?", (like, candidates)
            )
            chunk_map = {row["id"]: row for row in rows}
            fused = [(row["id"], 1.0 / (index + 1)) for index, row in enumerate(rows)]
        docs = self._documents_for(chunk_map.values())
        for chunk in chunk_map.values():
            doc = docs.get(chunk["doc_id"], {})
            chunk["doc_title"] = doc.get("title", "")
            chunk["doc_author"] = doc.get("author")
            chunk["doc_format"] = doc.get("format")
        scores = dict(fused)
        selected_ids = [chunk_id for chunk_id, _ in fused[:top_k]]
        if use_rerank and selected_ids:
            selected_ids = await self._rerank(question, selected_ids, chunk_map)
        top_chunks = [
            chunk_map[chunk_id] for chunk_id in selected_ids if chunk_id in chunk_map
        ]
        for chunk in top_chunks:
            chunk["_score"] = float(scores.get(chunk["id"], 0.0))
        question_terms = {term.lower() for term in question.split() if len(term) > 3}
        context_text = " ".join(str(chunk["content"]) for chunk in top_chunks).lower()
        matched = sum(1 for term in question_terms if term.strip(".,;:¿?¡!") in context_text)
        coverage = matched / len(question_terms) if question_terms else 0.0
        return {
            "bm25": [
                {
                    "chunk_id": row["id"],
                    "doc_id": row["doc_id"],
                    "score": round(float(row.get("score", 0.0)), 5),
                    "page": row.get("page_start"),
                }
                for row in bm25_rows[:20]
            ],
            "vector": [
                {
                    "chunk_id": chunk_id,
                    "score": round(vector_scores.get(chunk_id, 0.0), 5),
                }
                for chunk_id in vector_ids[:20]
            ],
            "fused": [
                {"chunk_id": chunk_id, "score": round(score, 6)}
                for chunk_id, score in fused[:30]
            ],
            "top_k": top_k,
            "chunks": top_chunks,
            "chunk_map": chunk_map,
            "docs": docs,
            "coverage": round(coverage, 4),
            "scope_ids": scope_ids,
            "warnings": warnings,
            "candidates": len(fused),
        }

    def _empty_result(
        self, top_k: int, candidates: int, scope_ids: list[str], warning: str
    ) -> dict[str, Any]:
        return {
            "bm25": [],
            "vector": [],
            "fused": [],
            "top_k": top_k,
            "chunks": [],
            "chunk_map": {},
            "docs": {},
            "coverage": 0.0,
            "scope_ids": scope_ids,
            "warnings": [warning],
            "candidates": candidates,
        }

    async def _rerank(
        self, question: str, chunk_ids: list[str], chunk_map: dict[str, dict[str, Any]]
    ) -> list[str]:
        try:
            from app.llm.rerank import get_reranker

            reranker = get_reranker(self.container)
            ranked = await reranker.rerank(
                question, [chunk_map[chunk_id] for chunk_id in chunk_ids if chunk_id in chunk_map]
            )
            if ranked:
                return [chunk["id"] for chunk in ranked]
        except Exception as exc:
            logger.info("Rerank no aplicado: %s", type(exc).__name__)
        return chunk_ids

    def _documents_for(self, chunks: Any) -> dict[str, dict[str, Any]]:
        doc_ids = sorted({chunk["doc_id"] for chunk in chunks})
        if not doc_ids:
            return {}
        placeholders = ",".join("?" for _ in doc_ids)
        rows = self.container.db.query_all(
            "SELECT id, title, author, format, language FROM documents "
            f"WHERE id IN ({placeholders})",
            tuple(doc_ids),
        )
        return {row["id"]: row for row in rows}
