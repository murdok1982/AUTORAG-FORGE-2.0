"""Verificación canónica de citas: integridad, fuente, scope y extracto."""

from __future__ import annotations

import hashlib

from app.contracts import Citation, CitationVerificationResult
from app.rag.citations import (
    build_citations,
    validate_citation,
    verify_all,
    verify_citation,
)

CONTENT = "La recuperación híbrida combina búsqueda léxica BM25 con vectores densos."
CONTENT_HASH = hashlib.sha256(CONTENT.encode("utf-8")).hexdigest()
DOC = {
    "id": "doc_1",
    "title": "Manual",
    "sha256": "a" * 64,
    "format": "pdf",
}
CHUNK = {
    "id": "chk_1",
    "doc_id": "doc_1",
    "content": CONTENT,
    "content_hash": CONTENT_HASH,
    "section": "Capítulo 1",
    "page_start": 2,
    "page_end": 2,
    "version": 1,
    "doc_format": "pdf",
    "doc_sha256": "a" * 64,
    "doc_title": "Manual",
}


def citation(**overrides: object) -> Citation:
    base = build_citations([CHUNK])[0]
    for key, value in overrides.items():
        setattr(base, key, value)
    return base


def verify(
    cit: Citation, chunk: dict | None = CHUNK, **kwargs: object
) -> CitationVerificationResult:
    return verify_citation(
        cit,
        chunk,
        "Manual",
        docs={"doc_1": DOC},
        **kwargs,  # type: ignore[arg-type]
    )


def test_build_citation_carries_provenance() -> None:
    cit = build_citations([CHUNK])[0]
    assert cit.chunk_hash == CONTENT_HASH
    assert cit.doc_sha256 == "a" * 64
    assert cit.doc_version == 1
    assert cit.source == "pdf"


def test_valid_citation_has_independent_flags() -> None:
    result = verify(citation())
    assert result.valid
    assert result.source_valid
    assert result.integrity_valid
    assert result.excerpt_valid
    assert result.page_valid
    assert result.section_valid
    assert result.scope_valid
    assert result.semantic_support == 1.0
    assert result.rejection_code is None
    assert result.rejection_reason is None
    assert result.verified_at


def test_missing_hash_is_rejected_in_strict_mode() -> None:
    chunk = {**CHUNK}
    chunk.pop("content_hash")
    cit = citation(chunk_hash=None)
    result = verify(cit, chunk)
    assert not result.valid
    assert result.rejection_code == "HASH_MISSING"


def test_malformed_hash_is_rejected() -> None:
    chunk = {**CHUNK, "content_hash": "not-a-sha256"}
    result = verify(citation(chunk_hash="not-a-sha256"), chunk)
    assert not result.valid
    assert result.rejection_code == "HASH_MALFORMED"


def test_chunk_content_tampering_is_detected() -> None:
    chunk = {**CHUNK, "content": CONTENT + " alterado"}
    result = verify(citation(), chunk)
    assert not result.valid
    assert result.rejection_code == "HASH_MISMATCH"


def test_citation_hash_tampering_is_detected() -> None:
    result = verify(citation(chunk_hash="0" * 64))
    assert not result.valid
    assert result.rejection_code == "CITATION_HASH_MISMATCH"


def test_document_hash_tampering_is_detected() -> None:
    result = verify(citation(doc_sha256="b" * 64))
    assert not result.valid
    assert result.rejection_code == "DOC_HASH_MISMATCH"


def test_scope_violation_is_rejected() -> None:
    result = verify(citation(), scope_ids=["doc_other"])
    assert not result.valid
    assert result.rejection_code == "SCOPE_VIOLATION"
    assert not result.scope_valid
    assert result.source_valid


def test_scope_allows_authorized_document() -> None:
    result = verify(citation(), scope_ids=["doc_1"])
    assert result.valid


def test_page_out_of_range_is_rejected() -> None:
    result = verify(citation(page_start=1, page_end=2))
    assert not result.valid
    assert result.rejection_code == "PAGE_OUT_OF_RANGE"


def test_missing_pages_are_rejected_when_chunk_has_pages() -> None:
    result = verify(citation(page_start=None, page_end=None))
    assert not result.valid
    assert result.rejection_code == "PAGE_OUT_OF_RANGE"


def test_section_mismatch_is_rejected() -> None:
    result = verify(citation(chapter="Capítulo 9"))
    assert not result.valid
    assert result.rejection_code == "SECTION_MISMATCH"


def test_tampered_excerpt_is_rejected_with_reason() -> None:
    result = verify(citation(excerpt="Frase que no existe en el documento."))
    assert not result.valid
    assert result.rejection_code == "EXCERPT_NOT_FOUND"
    assert result.integrity_valid


def test_missing_chunk_is_rejected() -> None:
    result = verify(citation(), None)
    assert not result.valid
    assert result.rejection_code == "CHUNK_NOT_FOUND"


def test_missing_document_is_rejected() -> None:
    result = verify_citation(
        citation(),
        CHUNK,
        "Manual",
        docs={},
        require_hash=True,
    )
    assert not result.valid
    assert result.rejection_code == "SOURCE_MISMATCH"


def test_title_mismatch_is_rejected() -> None:
    result = verify_citation(citation(), CHUNK, "Otro título", docs={"doc_1": DOC})
    assert not result.valid
    assert result.rejection_code == "TITLE_MISMATCH"


def test_verify_all_returns_results_for_every_citation() -> None:
    good = citation()
    bad = citation(citation_id="CIT-002", excerpt="inexistente")
    valid, invalid, results = verify_all(
        [good, bad],
        {"chk_1": CHUNK},
        {"doc_1": DOC},
        require_hash=True,
    )
    assert [item.citation_id for item in valid] == ["CIT-001"]
    assert invalid == ["CIT-002"]
    assert len(results) == 2
    assert results[0].valid
    assert results[1].rejection_code == "EXCERPT_NOT_FOUND"


def test_legacy_validation_accepts_synthetic_chunk_without_hash() -> None:
    synthetic = {
        "id": "chk_syn",
        "doc_id": "doc_1",
        "content": CONTENT,
        "doc_title": "Manual",
    }
    cit = build_citations([synthetic])[0]
    assert validate_citation(cit, synthetic, "Manual")
