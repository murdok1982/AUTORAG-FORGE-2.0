from __future__ import annotations

from types import SimpleNamespace

from app.rag.planner import analyze_query, build_plan

SETTINGS = SimpleNamespace(
    rag_top_k=8,
    rag_candidates=40,
    rag_bm25_weight=1.0,
    rag_vector_weight=1.25,
    rag_neighbor_expansion=True,
    rag_neighbor_limit=4,
)


def test_intent_detection_spanish() -> None:
    assert analyze_query("¿Cuál es la diferencia entre BM25 y vectores?").intent == "COMPARATIVE"
    assert analyze_query("¿Cuándo se publicó el informe de 2024?").intent == "TEMPORAL"
    assert analyze_query("¿Qué relación hay entre las entidades del grafo?").intent == "RELATIONAL"
    assert analyze_query("¿Cómo instalar el sistema paso a paso?").intent == "PROCEDURAL"
    assert analyze_query("¿Qué es la recuperación híbrida?").intent == "FACTUAL"


def test_temporal_marker_sets_year_signal() -> None:
    profile = analyze_query("Evolución del sistema entre 2019 y 2024")
    assert profile.needs_temporal is True
    assert "year" in profile.signals


def test_complexity_thresholds() -> None:
    assert analyze_query("¿Qué es RRF?").complexity == "SIMPLE"
    assert analyze_query("¿Qué es la recuperación híbrida y cómo funciona?").complexity == (
        "MODERATE"
    )
    long_question = " ".join(["palabra"] * 30) + "?"
    assert analyze_query(long_question).complexity == "COMPLEX"


def test_simple_query_disables_optional_stages() -> None:
    plan = build_plan("¿Qué es RRF?", SETTINGS, mode="HYBRID")
    assert plan.use_bm25 and plan.use_vector
    assert plan.use_rerank is False
    assert plan.expand_neighbors is False
    assert plan.graph_expansion is False
    assert plan.bm25_weight == 1.0
    assert plan.vector_weight == 1.25
    assert any("simple" in reason for reason in plan.reasons)
    assert any("pesos" in reason.lower() for reason in plan.reasons)


def test_comparative_query_expands_and_reranks() -> None:
    plan = build_plan(
        "Compara la postura del documento A frente al documento B", SETTINGS, mode="HYBRID"
    )
    assert plan.profile.intent == "COMPARATIVE"
    assert plan.use_rerank is True
    assert plan.candidates >= 40
    assert plan.profile.needs_multi_doc is True


def test_relational_intent_requests_graph_expansion() -> None:
    plan = build_plan("¿Qué relación hay entre GraphRAG y las entidades?", SETTINGS)
    assert plan.profile.intent == "RELATIONAL"
    assert plan.graph_expansion is True


def test_contradiction_mode_never_reranks() -> None:
    plan = build_plan("Compara las posturas", SETTINGS, mode="CONTRADICTIONS")
    assert plan.use_rerank is False
    assert any("CONTRADICTIONS" in reason for reason in plan.reasons)


def test_scope_is_reported_not_used_to_filter() -> None:
    profile = analyze_query("¿Qué es RRF?", scope_active=True)
    assert profile.scope_active is True
    assert profile.to_dict()["scope_active"] is True


def test_plan_serialization_is_json_safe() -> None:
    plan = build_plan("¿Qué es RRF?", SETTINGS)
    payload = plan.to_dict()
    assert payload["engine"] == "heuristic-planner-v1"
    assert payload["steps"] == {
        "bm25": True,
        "vector": True,
        "rerank": False,
        "expand_neighbors": False,
        "graph_expansion": False,
    }
    assert isinstance(payload["reasons"], list)
    assert payload["profile"]["language"] in {"es", "en"}
