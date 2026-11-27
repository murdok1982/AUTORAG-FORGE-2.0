"""Análisis cruzado: coincidencias, refuerzos, matizaciones y contradicciones."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from app.core.container import ServiceContainer
from app.core.utils import new_id, utcnow
from app.db.repositories.graph import GraphRepository

logger = logging.getLogger(__name__)

CLASSIFICATIONS = (
    "coincidencia",
    "refuerzo",
    "ampliación",
    "matización",
    "contradicción",
    "información insuficiente",
)
NEGATION = re.compile(r"\b(no|nunca|jamás|ningún|ninguna|sin|carece|nadie)\b", re.IGNORECASE)
HEDGE = re.compile(
    r"\b(aunque|si bien|no obstante|sin embargo|en cierta medida|hasta cierto punto|"
    r"matiza|relativamente|parcialmente|podría|posiblemente)\b",
    re.IGNORECASE,
)
WORD = re.compile(r"[\wáéíóúñüÁÉÍÓÚÑÜ]{3,}", re.UNICODE)


def _tokens(text: str) -> set[str]:
    return {word.lower() for word in WORD.findall(text)}


def similarity(left: str, right: str) -> float:
    left_tokens = _tokens(left)
    right_tokens = _tokens(right)
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


class CrossAnalysisService:
    def __init__(self, container: ServiceContainer) -> None:
        self.container = container
        self.graph: GraphRepository = container.graph

    def classify(self, claim_a: str, claim_b: str) -> dict[str, Any]:
        score = similarity(claim_a, claim_b)
        negation_a = bool(NEGATION.search(claim_a))
        negation_b = bool(NEGATION.search(claim_b))
        hedge = bool(HEDGE.search(claim_a) or HEDGE.search(claim_b))
        tokens_a = _tokens(claim_a)
        tokens_b = _tokens(claim_b)
        subset = tokens_a <= tokens_b or tokens_b <= tokens_a
        length_ratio = min(len(claim_a), len(claim_b)) / max(1, max(len(claim_a), len(claim_b)))
        if score < 0.18:
            classification = "información insuficiente"
            confidence = 0.3
            explanation = "Los fragmentos no comparten suficiente vocabulario para compararlos."
        elif negation_a != negation_b and score >= 0.3:
            classification = "contradicción"
            confidence = min(0.9, 0.55 + score)
            explanation = "Una afirmación niega o invierte el contenido de la otra."
        elif score >= 0.72:
            classification = "coincidencia"
            confidence = min(0.95, 0.55 + score)
            explanation = (
                "Ambas afirmaciones expresan el mismo contenido con alta coincidencia léxica."
            )
        elif hedge and score >= 0.3:
            classification = "matización"
            confidence = 0.6
            explanation = "Una de las afirmaciones introduce reservas o condiciones sobre la otra."
        elif subset and score >= 0.3 and length_ratio < 0.75:
            classification = "ampliación"
            confidence = 0.55
            explanation = "Una afirmación desarrolla o añade detalle sobre la otra."
        elif score >= 0.45:
            classification = "refuerzo"
            confidence = 0.6
            explanation = "Las afirmaciones son compatibles y se apoyan mutuamente."
        else:
            classification = "información insuficiente"
            confidence = 0.35
            explanation = (
                "La relación temática no permite afirmar coincidencia ni contradicción; "
                "se requiere más contexto."
            )
        limitations = (
            "Clasificación léxica automatizada; no sustituye la lectura de las fuentes."
            if classification != "información insuficiente"
            else "Evidencia textual insuficiente para una clasificación fiable."
        )
        return {
            "classification": classification,
            "confidence": round(confidence, 3),
            "explanation": explanation,
            "limitations": limitations,
            "lexical_similarity": round(score, 4),
        }

    async def analyze_pair(self, doc_a: str, doc_b: str) -> list[dict[str, Any]]:
        claims_a = self.graph.claims_for_doc(doc_a, limit=40)
        claims_b = self.graph.claims_for_doc(doc_b, limit=40)
        if not claims_a or not claims_b:
            return []
        with self.container.db.transaction() as conn:
            conn.execute(
                "DELETE FROM insights WHERE kind='cross_analysis' AND "
                "((doc_a=? AND doc_b=?) OR (doc_a=? AND doc_b=?))",
                (doc_a, doc_b, doc_b, doc_a),
            )
        stored: list[dict[str, Any]] = []
        used_b: set[str] = set()
        for claim_a in claims_a:
            best: tuple[float, dict[str, Any]] | None = None
            for claim_b in claims_b:
                if claim_b["id"] in used_b:
                    continue
                score = similarity(claim_a["text"], claim_b["text"])
                if best is None or score > best[0]:
                    best = (score, claim_b)
            if best is None or best[0] < 0.25:
                continue
            claim_b = best[1]
            used_b.add(claim_b["id"])
            verdict = self.classify(claim_a["text"], claim_b["text"])
            insight = {
                "id": new_id("ins"),
                "kind": "cross_analysis",
                "doc_a": doc_a,
                "doc_b": doc_b,
                "claim_a": claim_a["text"],
                "claim_b": claim_b["text"],
                "classification": verdict["classification"],
                "explanation": verdict["explanation"],
                "confidence": verdict["confidence"],
                "limitations": verdict["limitations"],
                "evidence_a": {
                    "doc_id": doc_a,
                    "chunk_id": claim_a["chunk_id"],
                    "page": claim_a["page"],
                    "text": claim_a["text"],
                },
                "evidence_b": {
                    "doc_id": doc_b,
                    "chunk_id": claim_b["chunk_id"],
                    "page": claim_b["page"],
                    "text": claim_b["text"],
                },
                "model": "lexical-v1",
            }
            self._store(insight)
            stored.append(insight)
            if len(stored) >= 40:
                break
        return stored

    def _store(self, insight: dict[str, Any]) -> None:
        with self.container.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO insights(id, kind, doc_a, doc_b, claim_a, claim_b, classification,
                    explanation, confidence, limitations, evidence_a_json, evidence_b_json,
                    model, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    insight["id"],
                    insight["kind"],
                    insight["doc_a"],
                    insight["doc_b"],
                    insight["claim_a"],
                    insight["claim_b"],
                    insight["classification"],
                    insight["explanation"],
                    insight["confidence"],
                    insight["limitations"],
                    json.dumps(insight["evidence_a"], ensure_ascii=False),
                    json.dumps(insight["evidence_b"], ensure_ascii=False),
                    insight["model"],
                    utcnow(),
                ),
            )

    def related_documents(self, doc_id: str, limit: int = 3) -> list[str]:
        rows = self.container.db.query_all(
            """
            SELECT m2.doc_id AS other, COUNT(*) AS shared FROM entity_mentions m1
            JOIN entity_mentions m2 ON m1.entity_id = m2.entity_id
            WHERE m1.doc_id = ? AND m2.doc_id != ?
            GROUP BY m2.doc_id ORDER BY shared DESC LIMIT ?
            """,
            (doc_id, doc_id, limit),
        )
        related = [row["other"] for row in rows]
        if len(related) < limit:
            cross = self.container.db.query_all(
                """
                SELECT CASE WHEN doc_a=? THEN doc_b ELSE doc_a END AS other, MAX(similarity) AS s
                FROM crosslinks WHERE doc_a=? OR doc_b=?
                GROUP BY other ORDER BY s DESC LIMIT ?
                """,
                (doc_id, doc_id, doc_id, limit),
            )
            for row in cross:
                if row["other"] not in related:
                    related.append(row["other"])
                if len(related) >= limit:
                    break
        return related[:limit]

    async def analyze_document(self, doc_id: str) -> dict[str, Any]:
        total = 0
        pairs = 0
        for other in self.related_documents(doc_id):
            insights = await self.analyze_pair(doc_id, other)
            total += len(insights)
            pairs += 1
        return {"insights": total, "pairs": pairs, "related": self.related_documents(doc_id)}

    def list_insights(
        self,
        *,
        kind: str | None = None,
        classification: str | None = None,
        doc_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        conditions: list[str] = []
        params: list[Any] = []
        if kind:
            conditions.append("i.kind = ?")
            params.append(kind)
        if classification:
            conditions.append("i.classification = ?")
            params.append(classification)
        if doc_id:
            conditions.append("(i.doc_a = ? OR i.doc_b = ?)")
            params.extend([doc_id, doc_id])
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        rows = self.container.db.query_all(
            f"""
            SELECT i.*, da.title AS doc_a_title, db.title AS doc_b_title
            FROM insights i
            LEFT JOIN documents da ON da.id=i.doc_a
            LEFT JOIN documents db ON db.id=i.doc_b
            {where} ORDER BY i.confidence DESC, i.created_at DESC LIMIT ?
            """,
            (*params, limit),
        )
        for row in rows:
            row["evidence_a"] = json.loads(row.pop("evidence_a_json") or "{}")
            row["evidence_b"] = json.loads(row.pop("evidence_b_json") or "{}")
        return rows
