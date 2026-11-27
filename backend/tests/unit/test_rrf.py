from __future__ import annotations

from app.rag.retrieval import reciprocal_rank_fusion


def test_rrf_known_scores() -> None:
    fused = reciprocal_rank_fusion([["a", "b", "c"], ["b", "a"]], k=60)
    scores = dict(fused)
    assert scores["a"] == 1 / 61 + 1 / 62
    assert scores["b"] == 1 / 62 + 1 / 61
    assert scores["c"] == 1 / 63
    assert [chunk_id for chunk_id, _ in fused] == ["a", "b", "c"]


def test_rrf_tie_break_is_deterministic() -> None:
    fused = reciprocal_rank_fusion([["b", "a"], ["a", "b"]], k=60)
    assert [chunk_id for chunk_id, _ in fused] == ["a", "b"]
    assert fused[0][1] == fused[1][1]


def test_rrf_limit_and_empty_lists() -> None:
    assert reciprocal_rank_fusion([]) == []
    assert reciprocal_rank_fusion([[], []]) == []
    fused = reciprocal_rank_fusion(
        [["a", "b"], ["b", "c"]], k=10, limit=2
    )
    assert len(fused) == 2
    assert fused[0][0] == "b"


def test_rrf_single_list_preserves_order() -> None:
    fused = reciprocal_rank_fusion([["x", "y", "z"]], k=60)
    assert [chunk_id for chunk_id, _ in fused] == ["x", "y", "z"]


def test_rrf_changing_k_changes_scores_not_order() -> None:
    first = reciprocal_rank_fusion([["a", "b"], ["b", "a"]], k=1)
    second = reciprocal_rank_fusion([["a", "b"], ["b", "a"]], k=100)
    assert [c for c, _ in first] == [c for c, _ in second]
    assert first[0][1] > second[0][1]
