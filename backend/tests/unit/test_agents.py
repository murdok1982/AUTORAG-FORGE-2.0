from __future__ import annotations

from types import SimpleNamespace

from app.contracts import Citation
from app.rag.agents import EvidenceOrchestrator
from app.rag.planner import build_plan

SETTINGS = SimpleNamespace(
    rag_top_k=8,
    rag_candidates=40,
    rag_bm25_weight=1.0,
    rag_vector_weight=1.25,
    rag_neighbor_expansion=True,
    rag_neighbor_limit=4,
)
CHUNKS = [{"id": "chk_1", "doc_id": "doc_1", "content": "texto"}]
CITATION = Citation(
    citation_id="CIT-001",
    doc_id="doc_1",
    doc_title="Manual",
    chapter=None,
    page_start=1,
    page_end=1,
    chunk_id="chk_1",
    excerpt="texto",
)
CLAIMS_OK = [{"claim_id": "clm_1", "status": "LEVEL3_SUPPORTED"}]
SUMMARY_OK = {"total": 1, "supported": 1, "partial": 0, "unsupported": 0}


def run(**overrides):
    plan = build_plan("¿Qué es la recuperación híbrida?", SETTINGS)
    params = {
        "plan": plan,
        "chunks": CHUNKS,
        "scope_ids": None,
        "citations": [CITATION],
        "invalid_citations": [],
        "claims": CLAIMS_OK,
        "claim_summary": SUMMARY_OK,
    }
    params.update(overrides)
    return EvidenceOrchestrator().run(**params)


def test_happy_path_is_approved_with_all_agents() -> None:
    trace = run()
    assert trace.approved is True
    assert trace.security_failed is False
    assert [step.agent for step in trace.steps] == [
        "QUERY_ANALYST",
        "RETRIEVAL_SPECIALIST",
        "SECURITY_AUDITOR",
        "CITATION_AUDITOR",
        "CLAIM_VERIFIER",
        "QUALITY_CONTROLLER",
    ]
    assert all(step.status in {"OK", "SKIPPED"} for step in trace.steps)
    payload = trace.to_dict()
    assert payload["engine"] == "deterministic-supervisor-v1"
    assert payload["iterations"] == 1


def test_scope_violation_blocks_delivery() -> None:
    trace = run(chunks=[{"id": "chk_x", "doc_id": "doc_foreign"}], scope_ids=["doc_1"])
    security = next(step for step in trace.steps if step.agent == "SECURITY_AUDITOR")
    assert security.status == "FAILED"
    assert trace.security_failed is True
    assert trace.approved is False


def test_scope_within_allowlist_passes() -> None:
    trace = run(scope_ids=["doc_1"])
    security = next(step for step in trace.steps if step.agent == "SECURITY_AUDITOR")
    assert security.status == "OK"
    assert trace.approved is True


def test_invalid_citations_are_warned_not_hidden() -> None:
    trace = run(invalid_citations=["CIT-999"])
    audit = next(step for step in trace.steps if step.agent == "CITATION_AUDITOR")
    assert audit.status == "WARN"
    assert "1" in audit.detail
    assert trace.approved is True


def test_answer_without_citations_is_warned() -> None:
    trace = run(citations=[])
    audit = next(step for step in trace.steps if step.agent == "CITATION_AUDITOR")
    assert audit.status == "WARN"
    assert "sin citas" in audit.detail


def test_all_claims_unsupported_rejects_quality() -> None:
    trace = run(
        claims=[{"claim_id": "clm_1", "status": "INSUFFICIENT_EVIDENCE"}],
        claim_summary={"total": 1, "supported": 0, "partial": 0, "unsupported": 1},
    )
    quality = next(step for step in trace.steps if step.agent == "QUALITY_CONTROLLER")
    assert quality.status == "FAILED"
    assert trace.approved is False
    assert trace.security_failed is False


def test_no_claims_skips_verifier_but_approves() -> None:
    trace = run(
        claims=[],
        claim_summary={"total": 0, "supported": 0, "partial": 0, "unsupported": 0},
    )
    verifier = next(step for step in trace.steps if step.agent == "CLAIM_VERIFIER")
    assert verifier.status == "SKIPPED"
    assert trace.approved is True


def test_budget_limits_steps() -> None:
    plan = build_plan("¿Qué es RRF?", SETTINGS)
    trace = EvidenceOrchestrator(budget_steps=2).run(
        plan=plan,
        chunks=CHUNKS,
        scope_ids=None,
        citations=[CITATION],
        invalid_citations=[],
        claims=CLAIMS_OK,
        claim_summary=SUMMARY_OK,
    )
    assert len(trace.steps) == 2
    assert trace.budget_steps == 2
