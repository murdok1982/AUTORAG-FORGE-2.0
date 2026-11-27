from __future__ import annotations

import pytest

from app.llm.rerank import HeuristicReranker, get_reranker


def _chunks() -> list[dict]:
    return [
        {"id": "a", "content": "texto sin relación con la consulta"},
        {"id": "b", "content": "recuperación híbrida con grafos de conocimiento"},
        {"id": "c", "content": "grafos y recuperación vectorial local"},
    ]


@pytest.mark.asyncio
async def test_heuristic_rerank_orders_by_coverage() -> None:
    reranker = HeuristicReranker()
    ranked = await reranker.rerank("recuperación con grafos", _chunks())
    assert ranked[0]["id"] in {"b", "c"}
    assert ranked[-1]["id"] == "a"


@pytest.mark.asyncio
async def test_rerank_empty_query_keeps_order() -> None:
    reranker = HeuristicReranker()
    ranked = await reranker.rerank("", _chunks())
    assert [chunk["id"] for chunk in ranked] == ["a", "b", "c"]


def test_get_reranker_falls_back_to_heuristic(container) -> None:
    reranker = get_reranker(container)
    assert isinstance(reranker, HeuristicReranker)
