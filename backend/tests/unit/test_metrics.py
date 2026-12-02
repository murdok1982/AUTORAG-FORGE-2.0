from __future__ import annotations

import math

import pytest

from app.evaluation.metrics import (
    aggregate,
    answer_relevancy,
    citation_accuracy,
    citation_coverage,
    citation_precision,
    citation_recall,
    context_precision,
    context_relevance,
    evaluate_claims,
    evaluate_generation,
    evaluate_retrieval,
    faithfulness,
    groundedness,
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
    assert set(metrics) == {
        "recall_at_k",
        "precision_at_k",
        "mrr",
        "ndcg_at_k",
        "context_precision",
        "context_recall",
    }


def test_aggregate_mean() -> None:
    result = aggregate([{"recall_at_k": 1.0}, {"recall_at_k": 0.5}])
    assert result["recall_at_k"] == 0.75
    assert aggregate([]) == {}


def test_context_metrics_known_values() -> None:
    assert context_precision(["a", "b", "c", "d"], {"a", "d"}, 2) == 0.5
    assert context_precision([], {"a"}, 5) == 0.0
    assert context_relevance("cifrado postcuántico", "el cifrado postcuántico es local") == 1.0
    assert context_relevance("", "texto") == 0.0


def test_generation_metrics_are_deterministic() -> None:
    answer = "El cifrado es local. La telemetría no existe."
    context = "El cifrado es local y la telemetría no existe en el producto."
    assert answer_relevancy("cifrado local", answer) == 1.0
    assert groundedness(answer, context) > 0.7
    assert faithfulness(answer, context) == 1.0


def test_citation_metrics_and_coverage() -> None:
    citations = [
        {"citation_id": "CIT-001", "chunk_id": "a", "valid": True},
        {"citation_id": "CIT-002", "chunk_id": "z", "valid": True},
    ]
    assert citation_precision(citations, {"a", "b"}) == 0.5
    assert citation_recall(citations, {"a", "b"}) == 0.5
    assert citation_precision([], {"a"}) == 0.0
    assert citation_recall([], set()) == 0.0
    answer = "Primera afirmación [CIT-001]. Segunda afirmación sin cita."
    assert citation_coverage(answer, citations) == 0.5
    assert citation_coverage("", citations) == 0.0


def test_evaluate_generation_bundle() -> None:
    metrics = evaluate_generation(
        "¿Dónde se cifra?",
        "Se cifra en local [CIT-001].",
        ["El cifrado se realiza en local."],
        [{"citation_id": "CIT-001", "chunk_id": "a", "valid": True}],
        ["a"],
    )
    assert metrics["citation_precision"] == 1.0
    assert metrics["citation_recall"] == 1.0
    assert metrics["citation_coverage"] == 1.0
    assert 0.0 <= metrics["faithfulness"] <= 1.0


def test_evaluate_claims_known_values() -> None:
    claims = [
        {"status": "LEVEL3_SUPPORTED"},
        {"status": "LEVEL3_SUPPORTED"},
        {"status": "LEVEL3_PARTIAL"},
        {"status": "INSUFFICIENT_EVIDENCE"},
    ]
    metrics = evaluate_claims(claims)
    assert metrics["claim_support_rate"] == 0.5
    assert metrics["claim_partial_rate"] == 0.25
    assert metrics["claim_unsupported_rate"] == 0.25


def test_evaluate_claims_empty_is_zero() -> None:
    assert evaluate_claims([]) == {
        "claim_support_rate": 0.0,
        "claim_partial_rate": 0.0,
        "claim_unsupported_rate": 0.0,
    }
