from __future__ import annotations

from app.contracts import Citation
from app.rag.claims import (
    claim_summary,
    classify_claim,
    split_claims,
    verify_claim,
    verify_claims,
)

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


def test_split_claims_removes_markers_and_sources() -> None:
    answer = (
        "## Resumen\n"
        "- La recuperación híbrida combina BM25 y vectores [CIT-001].\n"
        "Fuentes: [CIT-001]\n"
    )
    claims = split_claims(answer)
    assert len(claims) == 1
    text, markers = claims[0]
    assert "CIT-001" not in text
    assert text.startswith("La recuperación híbrida")
    assert markers == ["CIT-001"]


def test_classify_claim_types() -> None:
    assert classify_claim("El sistema podría mejorar con más datos.", ["CIT-001"]) == "HYPOTHESIS"
    assert classify_claim("En 2024 se publicó el informe.", ["CIT-001"]) == "TEMPORAL_CLAIM"
    assert classify_claim("Por tanto, el modelo es equivalente.", ["CIT-001"]) == "INFERENCE"
    assert classify_claim("Sin embargo, el resultado difiere.", ["CIT-001", "CIT-002"]) == (
        "CONTRADICTION"
    )
    assert classify_claim("El sistema combina BM25 y vectores.", ["CIT-001"]) == "FACT"
    assert classify_claim("El sistema combina BM25 y vectores.", []) == "UNKNOWN"


def test_claim_without_evidence_is_insufficient() -> None:
    claim = verify_claim(
        "El sistema soporta billones de documentos.", [], {}, CHUNK, DOCS
    )
    assert claim.status == "INSUFFICIENT_EVIDENCE"
    assert claim.claim_type == "UNKNOWN"
    assert claim.confidence == 0.0
    assert claim.evidence == []


def test_claim_without_citation_inside_text_is_insufficient() -> None:
    claims = verify_claims(
        "El sistema soporta billones de documentos indexados.", [citation()], {"chk_1": CHUNK}, DOCS
    )
    assert len(claims) == 1
    assert claims[0].status == "INSUFFICIENT_EVIDENCE"


def test_claim_with_tampered_excerpt_stops_at_level1() -> None:
    claim = verify_claim(
        "La recuperación híbrida combina BM25 y vectores.",
        ["CIT-001"],
        {"CIT-001": citation("Fragmento manipulado que no existe.")},
        {"chk_1": CHUNK},
        DOCS,
    )
    assert claim.status == "LEVEL1_SOURCE"
    assert claim.evidence and claim.evidence[0].level == 1


def test_claim_with_missing_chunk_is_insufficient() -> None:
    claim = verify_claim(
        "La recuperación híbrida combina BM25 y vectores.",
        ["CIT-001"],
        {"CIT-001": citation()},
        {},
        DOCS,
    )
    assert claim.status == "INSUFFICIENT_EVIDENCE"


def test_supported_claim_reaches_level3() -> None:
    claim = verify_claim(
        "La recuperación híbrida combina búsqueda léxica BM25 con búsqueda vectorial.",
        ["CIT-001"],
        {"CIT-001": citation()},
        {"chk_1": CHUNK},
        DOCS,
    )
    assert claim.status == "LEVEL3_SUPPORTED"
    assert claim.claim_type == "FACT"
    assert 0.6 <= claim.confidence <= 1.0
    assert claim.method == "lexical_overlap"
    assert claim.evidence[0].level == 3


def test_partial_support_is_reported_honestly() -> None:
    claim = verify_claim(
        "La recuperación híbrida requiere grafos temporales y ontologías externas.",
        ["CIT-001"],
        {"CIT-001": citation()},
        {"chk_1": CHUNK},
        DOCS,
    )
    assert claim.status in {"LEVEL2_INTEGRITY", "LEVEL3_PARTIAL"}
    assert claim.confidence < 0.6


def test_claim_id_is_deterministic() -> None:
    first = verify_claim("Texto suficientemente largo de prueba.", ["CIT-001"], {}, {}, {})
    second = verify_claim("Texto  suficientemente largo de prueba.", ["CIT-001"], {}, {}, {})
    assert first.claim_id == second.claim_id
    assert first.claim_id.startswith("clm_")


def test_claim_summary_counts_statuses() -> None:
    claims = verify_claims(
        "La recuperación híbrida combina búsqueda léxica BM25 con vectores [CIT-001].\n"
        "El sistema soporta billones de documentos [CIT-001].",
        [citation()],
        {"chk_1": CHUNK},
        DOCS,
    )
    summary = claim_summary(claims)
    assert summary["total"] == 2
    assert summary["supported"] == 1
    assert summary["unsupported"] == 1
    assert 0.0 < summary["coverage"] < 1.0
    assert summary["method"] == "lexical_overlap"


def test_extractive_trailing_marker_stays_with_claim() -> None:
    answer = (
        "Según la evidencia recuperada en la biblioteca:\n\n"
        "- La recuperación híbrida combina búsqueda léxica BM25 con vectores. [CIT-001]"
    )
    claims = split_claims(answer)
    assert len(claims) == 1
    text, markers = claims[0]
    assert markers == ["CIT-001"]
    assert text.endswith("vectores.")
    verified = verify_claims(answer, [citation()], {"chk_1": CHUNK}, DOCS)
    assert verified[0].status == "LEVEL3_SUPPORTED"
    assert verified[0].claim_type == "FACT"
