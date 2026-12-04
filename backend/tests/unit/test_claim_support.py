"""Estados canónicos de respaldo, segunda evaluación y contradicción."""

from __future__ import annotations

from app.contracts import Citation
from app.rag.claims import claim_summary, verify_claim, verify_claims

CONTENT = (
    "La recuperación híbrida combina búsqueda léxica BM25 con búsqueda vectorial "
    "densa mediante fusión RRF. El sistema conserva la trazabilidad documental."
)
CHUNK = {
    "id": "chk_1",
    "doc_id": "doc_1",
    "content": CONTENT,
    "doc_title": "Manual",
    "page_start": 1,
    "page_end": 1,
}
DOCS = {"doc_1": {"id": "doc_1", "title": "Manual"}}


def citation(excerpt: str = CONTENT) -> Citation:
    return Citation(
        citation_id="CIT-001",
        doc_id="doc_1",
        doc_title="Manual",
        chapter=None,
        page_start=1,
        page_end=1,
        chunk_id="chk_1",
        excerpt=excerpt,
        valid=True,
    )


def verify(text: str, **kwargs: object) -> object:
    return verify_claim(
        text,
        ["CIT-001"],
        {"CIT-001": citation()},
        {"chk_1": CHUNK},
        DOCS,
        **kwargs,  # type: ignore[arg-type]
    )


def test_supported_claim_exposes_contract_fields() -> None:
    claim = verify(
        "La recuperación híbrida combina búsqueda léxica BM25 con búsqueda vectorial."
    )
    assert claim.support_status == "SUPPORTED"
    assert claim.claim_text == claim.text
    assert claim.evidence_ids == ["CIT-001"]
    assert claim.verification_method == "lexical_overlap+bigram"
    assert 0.0 < claim.secondary_support <= 1.0
    assert claim.decision_log
    payload = claim.to_dict()
    for key in (
        "claim_id",
        "claim_text",
        "claim_type",
        "evidence_ids",
        "support_status",
        "confidence",
        "contradictions",
        "verification_method",
        "decision_log",
    ):
        assert key in payload


def test_negation_conflict_is_marked_contradicted() -> None:
    claim = verify(
        "La recuperación híbrida no combina búsqueda léxica BM25 con búsqueda vectorial."
    )
    assert claim.support_status == "CONTRADICTED"
    assert claim.contradictions
    assert claim.contradictions[0]["reason"] == "polaridad_negacion"
    assert claim.confidence == 0.0


def test_tampered_excerpt_is_unverified() -> None:
    claim = verify_claim(
        "La recuperación híbrida combina búsqueda léxica BM25 con búsqueda vectorial.",
        ["CIT-001"],
        {"CIT-001": citation("extracto que no existe")},
        {"chk_1": CHUNK},
        DOCS,
    )
    assert claim.status == "LEVEL1_SOURCE"
    assert claim.support_status == "UNVERIFIED"


def test_configurable_threshold_downgrades_support() -> None:
    claim = verify(
        "La recuperación híbrida siempre combina búsqueda léxica BM25 con "
        "búsqueda vectorial.",
        support_threshold=0.99,
    )
    assert claim.support_status in {"PARTIALLY_SUPPORTED", "INSUFFICIENT_EVIDENCE"}
    assert claim.support_status != "SUPPORTED"


def test_summary_counts_contradicted_and_rejected() -> None:
    claims = verify_claims(
        "La recuperación híbrida combina búsqueda léxica BM25 con búsqueda vectorial. [CIT-001]\n"
        "La recuperación híbrida no combina búsqueda léxica BM25 con búsqueda vectorial. [CIT-001]",
        [citation()],
        {"chk_1": CHUNK},
        DOCS,
    )
    summary = claim_summary(claims)
    assert summary["total"] == 2
    assert summary["supported"] == 1
    assert summary["contradicted"] == 1
    assert summary["rejected"] == 1
    assert summary["verification_method"] == "lexical_overlap+bigram"
