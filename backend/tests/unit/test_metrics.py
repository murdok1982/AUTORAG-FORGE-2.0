from __future__ import annotations

import math

import pytest

from app.evaluation.metrics import (
    aggregate,
    citation_accuracy,
    evaluate_retrieval,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)


def test_recall_and_precision_known_values() -> None:
    retrieved = ["a", "b", "c"]
    relevant = {"b", "d"}
    assert recall_at_k(retrieved, relevant, 3) == 1 / 2
    assert recall_at_k(retrieved, relevant, 1) == 0.0
    assert precision_at_k(retrieved, relevant, 3) == pytest.approx(1 / 3)
    assert precision_at_k(retrieved, relevant, 0) == 0.0


def test_recall_perfect_and_empty() -> None:
    assert recall_at_k(["x", "y"], {"x", "y"}, 2) == 1.0
    assert recall_at_k(["x"], set(), 1) == 0.0
    assert precision_at_k(["x"], set(), 1) == 0.0


def test_mrr_first_relevant_rank() -> None:
    assert reciprocal_rank(["a", "b", "c"], {"b"}) == 0.5
    assert reciprocal_rank(["a", "b"], {"a"}) == 1.0
    assert reciprocal_rank(["a"], {"z"}) == 0.0


def test_ndcg_known_value() -> None:
    expected = (1 / math.log2(3)) / (1 / math.log2(2))
    assert ndcg_at_k(["a", "b", "c"], {"b"}, 3) == pytest.approx(expected)
    assert ndcg_at_k(["b"], {"b"}, 1) == 1.0
    assert ndcg_at_k(["a"], set(), 1) == 0.0


def test_citation_accuracy() -> None:
    assert citation_accuracy([]) == 1.0
    assert citation_accuracy([{"valid": True}, {"valid": False}]) == 0.5


def test_evaluate_retrieval_bundle() -> None:
    metrics = evaluate_retrieval(["a", "b", "c"], ["b", "z"], k=3)
    assert metrics["mrr"] == 0.5
    assert metrics["recall_at_k"] == 0.5
    assert metrics["precision_at_k"] == pytest.approx(1 / 3, abs=1e-4)
    assert set(metrics) == {"recall_at_k", "precision_at_k", "mrr", "ndcg_at_k"}


def test_aggregate_mean() -> None:
    result = aggregate([{"recall_at_k": 1.0}, {"recall_at_k": 0.5}])
    assert result["recall_at_k"] == 0.75
    assert aggregate([]) == {}
