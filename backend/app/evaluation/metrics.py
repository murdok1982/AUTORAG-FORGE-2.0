"""Métricas de evaluación RAG verificables por fórmula."""

from __future__ import annotations

import math
from typing import Any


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
    }


def aggregate(metrics: list[dict[str, float]]) -> dict[str, float]:
    if not metrics:
        return {}
    keys = set(metrics[0])
    return {
        key: round(sum(item.get(key, 0.0) for item in metrics) / len(metrics), 4)
        for key in sorted(keys)
    }
