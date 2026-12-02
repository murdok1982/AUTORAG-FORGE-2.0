"""Métricas de evaluación RAG verificables por fórmula.

Las métricas de generación son *heurísticas léxicas deterministas*: no simulan
un juez LLM ni producen puntuaciones inventadas. Se declaran como tales en la
API y en la documentación.
"""

from __future__ import annotations

import math
import re
from typing import Any

TERM = re.compile(r"[\wáéíóúñüÁÉÍÓÚÑÜ]{4,}", re.UNICODE)
SENTENCE = re.compile(r"[^.!?¡¿\n]+[.!?]?", re.UNICODE)


def _terms(text: str) -> set[str]:
    return {match.group(0).lower() for match in TERM.finditer(text)}


def recall_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    return len(set(retrieved[:k]) & relevant) / len(relevant)


def precision_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if k <= 0:
        return 0.0
    return len(set(retrieved[:k]) & relevant) / k


def reciprocal_rank(retrieved: list[str], relevant: set[str]) -> float:
    for rank, chunk_id in enumerate(retrieved, start=1):
        if chunk_id in relevant:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    dcg = 0.0
    for rank, chunk_id in enumerate(retrieved[:k], start=1):
        if chunk_id in relevant:
            dcg += 1.0 / math.log2(rank + 1)
    ideal = sum(1.0 / math.log2(rank + 1) for rank in range(1, min(len(relevant), k) + 1))
    return dcg / ideal if ideal else 0.0


def context_precision(retrieved: list[str], relevant: set[str], k: int) -> float:
    """Proporción del contexto recuperado que es evidencia esperada."""
    window = retrieved[:k]
    if not window:
        return 0.0
    return len(set(window) & relevant) / len(window)


def context_recall(retrieved: list[str], relevant: set[str], k: int) -> float:
    """Fracción de evidencia esperada presente en el contexto recuperado."""
    return recall_at_k(retrieved, relevant, k)


def context_relevance(question: str, context_text: str) -> float:
    query_terms = _terms(question)
    if not query_terms:
        return 0.0
    return len(query_terms & _terms(context_text)) / len(query_terms)


def answer_relevancy(question: str, answer: str) -> float:
    query_terms = _terms(question)
    if not query_terms:
        return 0.0
    return len(query_terms & _terms(answer)) / len(query_terms)


def groundedness(answer: str, context_text: str) -> float:
    """Fracción de términos sustantivos de la respuesta presentes en el contexto."""
    answer_terms = _terms(answer)
    if not answer_terms:
        return 1.0
    return len(answer_terms & _terms(context_text)) / len(answer_terms)


def faithfulness(answer: str, context_text: str) -> float:
    """Fracción de oraciones de la respuesta ancladas al contexto (>=60% de términos)."""
    context_terms = _terms(context_text)
    sentences = [match.group(0).strip() for match in SENTENCE.finditer(answer)]
    sentences = [sentence for sentence in sentences if len(sentence) > 8]
    if not sentences:
        return 1.0
    supported = 0
    for sentence in sentences:
        terms = _terms(sentence)
        if not terms:
            supported += 1
            continue
        if len(terms & context_terms) / len(terms) >= 0.6:
            supported += 1
    return supported / len(sentences)


def citation_precision(citations: list[dict[str, Any]], relevant: set[str]) -> float:
    if not citations:
        return 0.0
    cited = {str(citation.get("chunk_id")) for citation in citations}
    return len(cited & relevant) / len(cited)


def citation_recall(citations: list[dict[str, Any]], relevant: set[str]) -> float:
    if not relevant:
        return 0.0
    cited = {str(citation.get("chunk_id")) for citation in citations}
    return len(cited & relevant) / len(relevant)


def citation_coverage(answer: str, citations: list[dict[str, Any]]) -> float:
    """Fracción de oraciones con al menos un marcador CIT-XXX válido."""
    sentences = [match.group(0).strip() for match in SENTENCE.finditer(answer)]
    sentences = [sentence for sentence in sentences if len(sentence) > 8]
    if not sentences:
        return 0.0
    valid_ids = {
        str(citation.get("citation_id")) for citation in citations if citation.get("valid", True)
    }
    if not valid_ids:
        return 0.0
    covered = sum(
        1 for sentence in sentences if any(marker in sentence for marker in valid_ids)
    )
    return covered / len(sentences)


def evaluate_claims(claims: list[dict[str, Any]]) -> dict[str, float]:
    """Métricas deterministas de respaldo por afirmación.

    Se basan en el estado calculado por ``app.rag.claims``: no evalúan con un
    juez LLM ni convierten el respaldo léxico en probabilidad de verdad.
    """
    total = len(claims)
    if not total:
        return {
            "claim_support_rate": 0.0,
            "claim_partial_rate": 0.0,
            "claim_unsupported_rate": 0.0,
        }
    supported = sum(1 for claim in claims if claim.get("status") == "LEVEL3_SUPPORTED")
    partial = sum(1 for claim in claims if claim.get("status") == "LEVEL3_PARTIAL")
    unsupported = total - supported - partial
    return {
        "claim_support_rate": round(supported / total, 4),
        "claim_partial_rate": round(partial / total, 4),
        "claim_unsupported_rate": round(unsupported / total, 4),
    }


def citation_accuracy(citations: list[dict[str, Any]]) -> float:
    if not citations:
        return 1.0
    return sum(1 for citation in citations if citation.get("valid")) / len(citations)


def evaluate_retrieval(
    retrieved: list[str], relevant: list[str], k: int
) -> dict[str, float]:
    relevant_set = set(relevant)
    return {
        "recall_at_k": round(recall_at_k(retrieved, relevant_set, k), 4),
        "precision_at_k": round(precision_at_k(retrieved, relevant_set, k), 4),
        "mrr": round(reciprocal_rank(retrieved, relevant_set), 4),
        "ndcg_at_k": round(ndcg_at_k(retrieved, relevant_set, k), 4),
        "context_precision": round(context_precision(retrieved, relevant_set, k), 4),
        "context_recall": round(context_recall(retrieved, relevant_set, k), 4),
    }


def evaluate_generation(
    question: str,
    answer: str,
    context_texts: list[str],
    citations: list[dict[str, Any]],
    relevant: list[str],
) -> dict[str, float]:
    """Métricas deterministas de generación/citas (sin juez LLM)."""
    context_text = "\n".join(context_texts)
    relevant_set = set(relevant)
    cited = [citation for citation in citations if citation.get("valid", True)]
    return {
        "answer_relevancy": round(answer_relevancy(question, answer), 4),
        "groundedness": round(groundedness(answer, context_text), 4),
        "faithfulness": round(faithfulness(answer, context_text), 4),
        "citation_accuracy": round(citation_accuracy(citations), 4),
        "citation_precision": round(citation_precision(cited, relevant_set), 4),
        "citation_recall": round(citation_recall(cited, relevant_set), 4),
        "citation_coverage": round(citation_coverage(answer, cited), 4),
    }


def aggregate(metrics: list[dict[str, float]]) -> dict[str, float]:
    if not metrics:
        return {}
    keys = set(metrics[0])
    return {
        key: round(sum(item.get(key, 0.0) for item in metrics) / len(metrics), 4)
        for key in sorted(keys)
    }
