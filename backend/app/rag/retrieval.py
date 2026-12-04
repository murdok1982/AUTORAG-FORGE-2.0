"""Recuperación híbrida: BM25 + vectorial + RRF + reranking local.

Invariante de seguridad: si existe un ``ScopeFilter`` activo, **ninguna**
fuente de recuperación (BM25, vectorial, fallback léxico, expansión de
vecinos o reranking) puede devolver chunks de documentos fuera del scope.
El filtro se aplica en SQL/Qdrant y se vuelve a comprobar en memoria antes de
construir el contexto y las citas.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from app.core.container import ServiceContainer
from app.rag.planner import RetrievalPlan

logger = logging.getLogger(__name__)


def reciprocal_rank_fusion(
    rankings: list[list[str]],
    *,
    k: int = 60,
    limit: int | None = None,
    weights: list[float] | None = None,
) -> list[tuple[str, float]]:
    """Fusiona listas ordenadas de IDs con Weighted Reciprocal Rank Fusion."""
    scores: dict[str, float] = {}
    for index, ranking in enumerate(rankings):
        weight = 1.0
        if weights is not None and index < len(weights):
            weight = float(weights[index])
        if weight <= 0:
            continue
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + weight / (k + rank)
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

    @staticmethod
    def _apply_scope(
        chunks: dict[str, dict[str, Any]], scope_ids: list[str] | None
    ) -> dict[str, dict[str, Any]]:
        """Segunda barrera: descarta cualquier chunk fuera del scope autorizado."""
        if scope_ids is None:
            return chunks
        allowed = set(scope_ids)
        return {
            chunk_id: chunk
            for chunk_id, chunk in chunks.items()
            if str(chunk.get("doc_id")) in allowed
        }

    def _lexical_fallback(
        self,
        question: str,
        *,
        limit: int,
        scope_ids: list[str] | None,
    ) -> list[dict[str, Any]]:
        escaped = (
            question[:80].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        like = f"%{escaped}%"
        params: list[Any] = [like]
        doc_filter = ""
        if scope_ids is not None:
            if not scope_ids:
                return []
            placeholders = ",".join("?" for _ in scope_ids)
            doc_filter = f" AND doc_id IN ({placeholders})"
            params.extend(scope_ids)
        params.append(limit)
        return self.container.db.query_all(
            f"SELECT * FROM chunks WHERE content LIKE ? ESCAPE '\\'{doc_filter} "
            "ORDER BY id LIMIT ?",
            tuple(params),
        )

    async def retrieve(
        self,
        question: str,
        *,
        top_k: int | None = None,
        candidates: int | None = None,
        scope: ScopeFilter | None = None,
        use_rerank: bool | None = None,
        expand_neighbors: bool | None = None,
        plan: RetrievalPlan | None = None,
    ) -> dict[str, Any]:
        settings = self.container.settings
        top_k = top_k or (plan.top_k if plan else None) or int(
            self.container.settings_repo.get("rag_top_k", settings.rag_top_k)
        )
        candidates = candidates or (plan.candidates if plan else None) or max(
            settings.rag_candidates, top_k * 4
        )
        if use_rerank is None:
            use_rerank = plan.use_rerank if plan else True
        scope_ids = self.resolve_scope(scope)
        if scope_ids is not None and not scope_ids:
            return self._empty_result(
                top_k, candidates, scope_ids, "El alcance seleccionado no contiene documentos", plan
            )
        warnings: list[str] = []
        bm25_rows = (
            self.container.chunks.bm25(question, limit=candidates, doc_ids=scope_ids)
            if (plan is None or plan.use_bm25)
            else []
        )
        bm25_ids = [row["id"] for row in bm25_rows]
        vector_ids: list[str] = []
        vector_scores: dict[str, float] = {}
        if plan is None or plan.use_vector:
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
            [bm25_ids, vector_ids],
            k=settings.rag_rrf_k,
            limit=candidates,
            weights=[
                plan.bm25_weight if plan else settings.rag_bm25_weight,
                plan.vector_weight if plan else settings.rag_vector_weight,
            ],
        )
        chunk_ids = [chunk_id for chunk_id, _ in fused]
        chunk_map = self.container.chunks.by_ids(chunk_ids)
        fused = [(chunk_id, score) for chunk_id, score in fused if chunk_id in chunk_map]
        if not chunk_map and question.strip():
            # Fallback léxico tolerante si FTS5 no devuelve nada; respeta el scope.
            rows = self._lexical_fallback(question, limit=candidates, scope_ids=scope_ids)
            chunk_map = {row["id"]: row for row in rows}
            fused = [(row["id"], 1.0 / (index + 1)) for index, row in enumerate(rows)]
        # Tercera barrera: nada que no esté autorizado puede entrar al contexto.
        chunk_map = self._apply_scope(chunk_map, scope_ids)
        fused = [(chunk_id, score) for chunk_id, score in fused if chunk_id in chunk_map]
        docs = self._documents_for(chunk_map.values(), scope_ids)
        for chunk in chunk_map.values():
            doc = docs.get(chunk["doc_id"], {})
            chunk["doc_title"] = doc.get("title", "")
            chunk["doc_author"] = doc.get("author")
            chunk["doc_format"] = doc.get("format")
            chunk["doc_sha256"] = doc.get("sha256")
        scores = dict(fused)
        selected_ids = [chunk_id for chunk_id, _ in fused[:top_k]]
        if use_rerank and selected_ids:
            selected_ids = await self._rerank(question, selected_ids, chunk_map)
        expanded = 0
        if expand_neighbors is None:
            expand_neighbors = settings.rag_neighbor_expansion
        if expand_neighbors and selected_ids:
            selected_ids, added = self._expand_neighbors(
                selected_ids,
                chunk_map,
                scope_ids=scope_ids,
                limit=settings.rag_neighbor_limit,
            )
            expanded = len(added)
            for chunk in added:
                doc = docs.get(chunk["doc_id"], {})
                chunk["doc_title"] = doc.get("title", "")
                chunk["doc_author"] = doc.get("author")
                chunk["doc_format"] = doc.get("format")
                chunk["doc_sha256"] = doc.get("sha256")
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
            "expanded": expanded,
            "plan": plan.to_dict() if plan else None,
        }

    def _empty_result(
        self,
        top_k: int,
        candidates: int,
        scope_ids: list[str],
        warning: str,
        plan: RetrievalPlan | None = None,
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
            "expanded": 0,
            "plan": plan.to_dict() if plan else None,
        }

    async def _rerank(
        self, question: str, chunk_ids: list[str], chunk_map: dict[str, dict[str, Any]]
    ) -> list[str]:
        try:
            from app.llm.rerank import get_reranker

            reranker = get_reranker(self.container)
            ranked = await reranker.rerank(
                question,
                [
                    chunk_map[chunk_id]
                    for chunk_id in chunk_ids
                    if chunk_id in chunk_map
                ],
            )
            if ranked:
                # Solo se permite reordenar; nunca añadir IDs ajenos al conjunto.
                allowed = set(chunk_ids)
                reordered = [chunk["id"] for chunk in ranked if chunk["id"] in allowed]
                if reordered:
                    return reordered
        except Exception as exc:
            logger.info("Rerank no aplicado: %s", type(exc).__name__)
        return chunk_ids

    def _expand_neighbors(
        self,
        selected_ids: list[str],
        chunk_map: dict[str, dict[str, Any]],
        *,
        scope_ids: list[str] | None,
        limit: int,
    ) -> tuple[list[str], list[dict[str, Any]]]:
        """Expansión determinista de vecinos (parent-child) con scope y presupuesto."""
        if limit <= 0 or not selected_ids:
            return selected_ids, []
        budget = 6000 - sum(
            int(chunk_map[cid].get("token_count", 0) or 0)
            for cid in selected_ids
            if cid in chunk_map
        )
        if budget <= 0:
            return selected_ids, []
        result = list(selected_ids)
        present = set(result)
        added: list[dict[str, Any]] = []
        for chunk_id in selected_ids[:2]:
            chunk = chunk_map.get(chunk_id)
            if not chunk:
                continue
            doc_id = str(chunk["doc_id"])
            if scope_ids is not None and doc_id not in set(scope_ids):
                continue
            ordinal = int(chunk.get("ordinal", 0) or 0)
            section = chunk.get("section")
            rows = self.container.db.query_all(
                """
                SELECT * FROM chunks
                WHERE doc_id = ? AND ordinal BETWEEN ? AND ?
                  AND (? IS NULL OR section IS ?)
                ORDER BY ordinal
                """,
                (doc_id, max(0, ordinal - 1), ordinal + 1, section, section),
            )
            for row in rows:
                if len(added) >= limit or budget <= 0:
                    break
                if row["id"] in present:
                    continue
                if scope_ids is not None and str(row["doc_id"]) not in set(scope_ids):
                    continue
                cost = int(row.get("token_count", 0) or 0)
                if cost > budget:
                    continue
                budget -= cost
                row["_expanded"] = True
                chunk_map[row["id"]] = row
                added.append(row)
                result.append(row["id"])
                present.add(row["id"])
        return result, added

    def _documents_for(
        self, chunks: Any, scope_ids: list[str] | None = None
    ) -> dict[str, dict[str, Any]]:
        doc_ids = sorted({str(chunk["doc_id"]) for chunk in chunks})
        if scope_ids is not None:
            allowed = set(scope_ids)
            doc_ids = [doc_id for doc_id in doc_ids if doc_id in allowed]
        if not doc_ids:
            return {}
        placeholders = ",".join("?" for _ in doc_ids)
        rows = self.container.db.query_all(
            "SELECT id, title, author, format, language, sha256 FROM documents "
            f"WHERE id IN ({placeholders})",
            tuple(doc_ids),
        )
        return {row["id"]: row for row in rows}
