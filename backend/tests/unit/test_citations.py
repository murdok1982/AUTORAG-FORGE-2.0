from __future__ import annotations

import pytest

from app.contracts import Citation
from app.rag.citations import (
    build_citations,
    excerpt_for,
    extract_markers,
    filter_cited,
    validate_all,
    validate_citation,
)

CHUNK = {
    "id": "chk_abc",
    "doc_id": "doc_1",
    "page_start": 2,
    "page_end": 2,
    "section": "Capítulo 1",
    "content": (
        "La recuperación híbrida combina búsqueda léxica BM25 con búsqueda vectorial. "
        "La fusión RRF ordena los resultados y conserva la trazabilidad."
    ),
    "doc_title": "Manual",
}
DOC = {"id": "doc_1", "title": "Manual"}


def test_build_and_validate_citation() -> None:
    citations = build_citations([CHUNK], query="fusión RRF", limit=3)
    assert len(citations) == 1
    citation = citations[0]
    assert citation.citation_id == "CIT-001"
    assert citation.valid
    assert validate_citation(citation, CHUNK, "Manual")


def test_tampered_excerpt_is_invalid() -> None:
    citation = build_citations([CHUNK])[0]
    citation.excerpt = "Esta frase no existe en el documento original."
    assert not validate_citation(citation, CHUNK, "Manual")


def test_wrong_document_is_invalid() -> None:
    citation = build_citations([CHUNK])[0]
    citation.doc_id = "doc_other"
    assert not validate_citation(citation, CHUNK, "Manual")


def test_missing_chunk_is_invalid() -> None:
    citation = build_citations([CHUNK])[0]
    assert not validate_citation(citation, None, "Manual")


def test_chunk_hash_integrity_is_verified() -> None:
    import hashlib

    content = "Evidencia íntegra del documento original."
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    chunk = {
        "id": "chk_hash",
        "doc_id": "doc_1",
        "content": content,
        "content_hash": digest,
        "doc_title": "Manual",
    }
    citation = build_citations([chunk])[0]
    assert citation.chunk_hash == digest
    assert validate_citation(citation, chunk, "Manual")
    tampered_chunk = {**chunk, "content": content + " alterado"}
    assert not validate_citation(citation, tampered_chunk, "Manual")
    citation.chunk_hash = "0" * 64
    assert not validate_citation(citation, chunk, "Manual")


def test_validate_all_reports_invalid_ids() -> None:
    citation = build_citations([CHUNK])[0]
    tampered = build_citations([{**CHUNK, "id": "chk_fake", "doc_id": "doc_fake"}])[0]
    tampered.citation_id = "CIT-002"
    valid, invalid = validate_all([citation, tampered], {"chk_abc": CHUNK}, {"doc_1": DOC})
    assert [item.citation_id for item in valid] == ["CIT-001"]
    assert invalid == ["CIT-002"]


def test_filter_cited_uses_markers() -> None:
    citations = build_citations([CHUNK], limit=2)
    extra = Citation(
        citation_id="CIT-002",
        doc_id="doc_1",
        doc_title="Manual",
        chapter=None,
        page_start=2,
        page_end=2,
        chunk_id="chk_other",
        excerpt="Otra evidencia",
        valid=True,
    )
    answer = "La respuesta usa [CIT-002] y también CIT-001."
    selected, cleaned = filter_cited(answer, [*citations, extra], [])
    assert [item.citation_id for item in selected] == ["CIT-002", "CIT-001"]
    assert "CIT-001" in cleaned


def test_filter_cited_marks_fabricated_marker() -> None:
    citations = build_citations([CHUNK])
    answer = "Afirmación inventada [CIT-999]."
    selected, cleaned = filter_cited(answer, citations, ["CIT-999"])
    # Una cita fabricada no puede sustituirse por una cita recuperada arbitraria.
    assert selected == []
    assert "CIT-999" not in cleaned
    assert "cita no verificada" in cleaned


def test_filter_cited_drops_unknown_marker_without_invalid_list() -> None:
    citations = build_citations([CHUNK])
    answer = "Hecho real [CIT-001] y hecho inventado [CIT-042]."
    selected, cleaned = filter_cited(answer, citations, [])
    assert [item.citation_id for item in selected] == ["CIT-001"]
    assert "CIT-042" not in cleaned
    assert "cita no verificada" in cleaned


def test_filter_cited_never_returns_invalid_citation() -> None:
    citation = build_citations([CHUNK])[0]
    citation.valid = False
    selected, cleaned = filter_cited("Texto [CIT-001].", [citation], ["CIT-001"])
    assert selected == []
    assert "CIT-001" not in cleaned


def test_filter_cited_normalizes_case_and_padding() -> None:
    citations = build_citations([CHUNK])
    selected, cleaned = filter_cited("Evidencia [cit-1].", citations, [])
    assert [item.citation_id for item in selected] == ["CIT-001"]
    assert "cita no verificada" not in cleaned


def test_filter_cited_collapses_placeholder_lists() -> None:
    citations = build_citations([CHUNK])
    answer = "Dato [CIT-500][CIT-501]."
    selected, cleaned = filter_cited(answer, citations, [])
    assert selected == []
    assert cleaned.count("cita no verificada") == 1


def test_excerpt_is_exact_substring() -> None:
    excerpt = excerpt_for(CHUNK["content"], "RRF", max_chars=60)
    assert excerpt.strip("…").strip() in CHUNK["content"]


def test_extract_markers_deduplicates_semantically() -> None:
    assert extract_markers("Texto [CIT-001] y CIT-002.") == ["CIT-001", "CIT-002"]


@pytest.mark.parametrize("marker", ["CIT-000", "CIT-999", "CIT-1000", "CIT-1"])
def test_marker_pattern_limits(marker: str) -> None:
    found = extract_markers(f"referencia {marker}")
    expected = f"CIT-{marker.split('-')[1].zfill(3)}"
    assert found == [expected]


def test_extract_markers_ignores_malformed_ids() -> None:
    assert extract_markers("CIT-ABC y CIT y CIT-") == []

