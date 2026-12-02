"""Laboratorio de evaluación RAG: datasets, ejecución y comparación."""

from __future__ import annotations

import json
import logging
from typing import Any

from app.core.container import ServiceContainer
from app.core.errors import NotFoundError, ValidationError
from app.core.utils import new_id, utcnow
from app.evaluation.metrics import (
    aggregate,
    evaluate_claims,
    evaluate_generation,
    evaluate_retrieval,
)
from app.rag.citations import build_citations, validate_all
from app.rag.claims import verify_claims
from app.rag.retrieval import RetrievalService

logger = logging.getLogger(__name__)


class EvaluationService:
    def __init__(self, container: ServiceContainer) -> None:
        self.container = container
        self.retrieval = RetrievalService(container)

    def validate_dataset(self, dataset: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not dataset:
            raise ValidationError("El dataset está vacío")
        if len(dataset) > 200:
            raise ValidationError("Máximo 200 consultas por evaluación")
        clean: list[dict[str, Any]] = []
        for index, item in enumerate(dataset):
            query = str(item.get("query", "")).strip()
            relevant = item.get("relevant_chunk_ids", [])
            if len(query) < 3:
                raise ValidationError(f"Consulta {index} demasiado corta")
            if not isinstance(relevant, list) or not relevant:
                raise ValidationError(f"Consulta {index} sin relevant_chunk_ids")
            ids = [str(chunk_id) for chunk_id in relevant[:50]]
            existing = self.container.chunks.by_ids(ids)
            missing = [chunk_id for chunk_id in ids if chunk_id not in existing]
            if missing:
                raise ValidationError(
                    f"Chunks inexistentes en la consulta {index}",
                    details={"missing": missing[:10]},
                )
            clean.append({"query": query, "relevant_chunk_ids": ids})
        return clean

    async def run(
        self,
        *,
        name: str,
        dataset: list[dict[str, Any]],
        top_k: int = 8,
        generate_answers: bool = False,
    ) -> dict[str, Any]:
        clean_dataset = self.validate_dataset(dataset)
        eval_id = new_id("evl")
        with self.container.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO evaluations(id, name, dataset_json, config_json, metrics_json,
                    status, created_at) VALUES (?,?,?,?,'{}','running',?)
                """,
                (
                    eval_id,
                    name[:200],
                    json.dumps(clean_dataset, ensure_ascii=False),
                    json.dumps({"top_k": top_k, "generate_answers": generate_answers}),
                    utcnow(),
                ),
            )
        per_query: list[dict[str, float]] = []
        citation_scores: list[float] = []
        try:
            for item in clean_dataset:
                result = await self.retrieval.retrieve(item["query"], top_k=top_k)
                retrieved_ids = [str(chunk["id"]) for chunk in result["chunks"]]
                metrics = evaluate_retrieval(
                    retrieved_ids, item["relevant_chunk_ids"], top_k
                )
                answer: str | None = None
                citations_payload: list[dict[str, Any]] = []
                claims_payload: list[dict[str, Any]] = []
                if generate_answers and result["chunks"]:
                    generation = await self.container.rag.answer.generate(
                        item["query"],
                        result["chunks"],
                        mode="HYBRID",
                        coverage=float(result["coverage"]),
                    )
                    answer = generation["answer"]
                    citations = build_citations(result["chunks"], query=item["query"])
                    valid, _invalid = validate_all(
                        citations, result["chunk_map"], result["docs"]
                    )
                    citations_payload = [citation.to_dict() for citation in valid]
                    claims = verify_claims(
                        answer, valid, result["chunk_map"], result["docs"]
                    )
                    claims_payload = [claim.to_dict() for claim in claims]
                    generation_metrics = evaluate_generation(
                        item["query"],
                        answer,
                        [str(chunk["content"]) for chunk in result["chunks"]],
                        citations_payload,
                        item["relevant_chunk_ids"],
                    )
                    metrics.update(generation_metrics)
                    metrics.update(evaluate_claims(claims_payload))
                    citation_scores.append(generation_metrics["citation_accuracy"])
                per_query.append(metrics)
                with self.container.db.transaction() as conn:
                    conn.execute(
                        """
                        INSERT INTO eval_results(id, evaluation_id, query, expected_json,
                            retrieved_json, metrics_json, answer, citations_json,
                            claims_json, created_at)
                        VALUES (?,?,?,?,?,?,?,?,?,?)
                        """,
                        (
                            new_id("evr"),
                            eval_id,
                            item["query"],
                            json.dumps(item["relevant_chunk_ids"]),
                            json.dumps(retrieved_ids),
                            json.dumps(metrics),
                            answer,
                            json.dumps(citations_payload, ensure_ascii=False),
                            json.dumps(claims_payload, ensure_ascii=False),
                            utcnow(),
                        ),
                    )
            aggregates = aggregate(per_query)
            if citation_scores:
                aggregates["citation_accuracy"] = round(
                    sum(citation_scores) / len(citation_scores), 4
                )
            aggregates["queries"] = len(per_query)
            with self.container.db.transaction() as conn:
                conn.execute(
                    "UPDATE evaluations SET status='completed', metrics_json=?, finished_at=? "
                    "WHERE id=?",
                    (json.dumps(aggregates), utcnow(), eval_id),
                )
        except Exception as exc:
            with self.container.db.transaction() as conn:
                conn.execute(
                    "UPDATE evaluations SET status='failed', metrics_json=?, finished_at=? "
                    "WHERE id=?",
                    (
                        json.dumps({"error": type(exc).__name__}),
                        utcnow(),
                        eval_id,
                    ),
                )
            raise
        self.container.audit.log(
            "evaluation_run", target=eval_id, details={"queries": len(clean_dataset)}
        )
        return self.get(eval_id)

    def list_evaluations(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.container.db.query_all(
            "SELECT * FROM evaluations ORDER BY created_at DESC LIMIT ?", (limit,)
        )
        for row in rows:
            row["metrics"] = json.loads(row.pop("metrics_json") or "{}")
            row["config"] = json.loads(row.pop("config_json") or "{}")
            row.pop("dataset_json", None)
        return rows

    def get(self, evaluation_id: str) -> dict[str, Any]:
        row = self.container.db.query_one(
            "SELECT * FROM evaluations WHERE id=?", (evaluation_id,)
        )
        if not row:
            raise NotFoundError("Evaluación no encontrada")
        evaluation = dict(row)
        evaluation["metrics"] = json.loads(evaluation.pop("metrics_json") or "{}")
        evaluation["config"] = json.loads(evaluation.pop("config_json") or "{}")
        evaluation["dataset"] = json.loads(evaluation.pop("dataset_json") or "[]")
        results = self.container.db.query_all(
            "SELECT * FROM eval_results WHERE evaluation_id=? ORDER BY created_at",
            (evaluation_id,),
        )
        for result in results:
            result["expected"] = json.loads(result.pop("expected_json") or "[]")
            result["retrieved"] = json.loads(result.pop("retrieved_json") or "[]")
            result["metrics"] = json.loads(result.pop("metrics_json") or "{}")
            result["citations"] = json.loads(result.pop("citations_json") or "[]")
            result["claims"] = json.loads(result.pop("claims_json") or "[]")
        evaluation["results"] = results
        return evaluation

    def compare(self, first_id: str, second_id: str) -> dict[str, Any]:
        first = self.get(first_id)
        second = self.get(second_id)
        keys = sorted(set(first["metrics"]) | set(second["metrics"]))
        return {
            "first": {"id": first_id, "name": first["name"], "metrics": first["metrics"]},
            "second": {"id": second_id, "name": second["name"], "metrics": second["metrics"]},
            "delta": {
                key: round(
                    float(second["metrics"].get(key, 0.0))
                    - float(first["metrics"].get(key, 0.0)),
                    4,
                )
                for key in keys
                if isinstance(first["metrics"].get(key, 0.0), (int, float))
                and isinstance(second["metrics"].get(key, 0.0), (int, float))
            },
        }

    def synthetic_dataset(self, doc_id: str, limit: int = 10) -> list[dict[str, Any]]:
        self.container.documents.get(doc_id)
        rows = self.container.db.query_all(
            "SELECT * FROM chunks WHERE doc_id=? ORDER BY ordinal LIMIT ?",
            (doc_id, max(1, min(limit, 50))),
        )
        dataset = []
        for row in rows:
            content = str(row["content"]).strip()
            if len(content) < 20:
                continue
            query = content[:160].split(". ")[0]
            dataset.append({"query": query, "relevant_chunk_ids": [row["id"]]})
        return dataset
