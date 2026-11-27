from __future__ import annotations

from app.rag.retrieval import reciprocal_rank_fusion


def test_weighted_rrf_changes_order_deterministically() -> None:
    lexical = ["a", "b", "c"]
    vector = ["c", "a", "b"]
    balanced = reciprocal_rank_fusion([lexical, vector], k=10)
    assert [item[0] for item in balanced] == ["a", "c", "b"]
    vector_heavy = reciprocal_rank_fusion(
        [lexical, vector], k=10, weights=[0.1, 3.0]
    )
    assert next(item[0] for item in vector_heavy) == "c"


def test_zero_weight_disables_a_source() -> None:
    fused = reciprocal_rank_fusion([["a", "b"], ["b", "c"]], weights=[0.0, 1.0])
    assert [item[0] for item in fused] == ["b", "c"]


def test_limit_is_applied_after_ordering() -> None:
    fused = reciprocal_rank_fusion([["a", "b", "c"]], limit=2)
    assert len(fused) == 2
    assert fused[0][0] == "a"


def test_ties_break_by_chunk_id() -> None:
    fused = reciprocal_rank_fusion([["b"], ["a"]])
    assert [item[0] for item in fused] == ["a", "b"]
