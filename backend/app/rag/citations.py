"""Construcción, validación y verificación estricta de citas."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from typing import Any

from app.contracts import Citation, CitationVerificationResult

MARKER = re.compile(r"\[?CIT-(\d{1,6})\]?", re.IGNORECASE)
WHITESPACE = re.compile(r"\s+")
UNVERIFIED = "[cita no verificada]"
SHA256_HEX = re.compile(r"[0-9a-f]{64}")
CONTENT_WORD = re.compile(r"[\wáéíóúñüÁÉÍÓÚÑÜ]{4,}", re.UNICODE)


def normalize(text: str) -> str:
    return WHITESPACE.sub(" ", text).strip()


def excerpt_for(content: str, query: str = "", max_chars: int = 420) -> str:
    content = normalize(content)
    if not content:
        return ""
    if len(content) <= max_chars:
        return content
    terms = [term for term in re.findall(r"[\wáéíóúñüÁÉÍÓÚÑÜ]{4,}", query)][:6]
    position = -1
    for term in terms:
        found = content.lower().find(term.lower())
        if found >= 0:
            position = found
            break
    if position < 0:
        return content[:max_chars].rsplit(" ", 1)[0] + "…"
    start = max(0, position - 80)
    end = min(len(content), start + max_chars)
    excerpt = content[start:end]
    if start > 0:
        excerpt = "…" + excerpt
    if end < len(content):
        excerpt = excerpt.rsplit(" ", 1)[0] + "…"
    return excerpt


def build_citations(
    chunks: list[dict[str, Any]],
    *,
    query: str = "",
    limit: int = 8,
) -> list[Citation]:
    citations: list[Citation] = []
    for index, chunk in enumerate(chunks[:limit], start=1):
        citations.append(
            Citation(
                citation_id=f"CIT-{index:03d}",
                doc_id=str(chunk["doc_id"]),
                doc_title=str(chunk.get("doc_title") or "Documento"),
                chapter=str(chunk.get("section")) if chunk.get("section") else None,
                page_start=chunk.get("page_start"),
                page_end=chunk.get("page_end"),
                chunk_id=str(chunk["id"]),
                excerpt=excerpt_for(str(chunk.get("content", "")), query),
                score=float(chunk.get("_score", 0.0)),
                valid=True,
                chunk_hash=str(chunk["content_hash"]) if chunk.get("content_hash") else None,
                doc_sha256=str(chunk["doc_sha256"]) if chunk.get("doc_sha256") else None,
                doc_version=int(chunk["version"]) if chunk.get("version") is not None else None,
                source=str(chunk.get("doc_format") or chunk.get("format") or "") or None,
            )
        )
    return citations


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _rejection(
    citation: Citation,
    *,
    code: str,
    reason: str,
    source_valid: bool,
    integrity_valid: bool,
    excerpt_valid: bool,
    page_valid: bool,
    section_valid: bool,
    scope_valid: bool,
    semantic_support: float,
    require_hash: bool,
) -> CitationVerificationResult:
    return CitationVerificationResult(
        citation_id=citation.citation_id,
        doc_id=citation.doc_id,
        chunk_id=citation.chunk_id,
        valid=False,
        source_valid=source_valid,
        integrity_valid=integrity_valid,
        excerpt_valid=excerpt_valid,
        page_valid=page_valid,
        section_valid=section_valid,
        scope_valid=scope_valid,
        semantic_support=semantic_support,
        rejection_code=code,
        rejection_reason=reason,
        verified_at=datetime.now(UTC).isoformat(),
        require_hash=require_hash,
        doc_version=citation.doc_version,
        source=citation.source,
    )


def _semantic_support(excerpt: str, content: str) -> float:
    """Apoyo léxico del extracto sobre el contenido; no es un juicio de verdad."""
    excerpt_terms = {
        term.lower() for term in CONTENT_WORD.findall(excerpt)
    }
    if not excerpt_terms:
        return 0.0
    content_terms = {term.lower() for term in CONTENT_WORD.findall(content)}
    return len(excerpt_terms & content_terms) / len(excerpt_terms)


def verify_citation(
    citation: Citation,
    chunk: dict[str, Any] | None,
    doc_title: str | None = None,
    *,
    docs: dict[str, dict[str, Any]] | None = None,
    scope_ids: list[str] | None = None,
    require_hash: bool = True,
) -> CitationVerificationResult:
    """Verificación canónica y auditable de una cita.

    Orden de comprobaciones: existencia/fuente, scope, integridad SHA-256,
    extracto, páginas y sección. ``require_hash`` debe ser ``True`` en documentos
    de producción; los fixtures puramente sintéticos pueden desactivarlo.
    """
    scope_valid = scope_ids is None or citation.doc_id in set(scope_ids)
    doc = docs.get(citation.doc_id) if docs is not None else None
    source_valid = bool(
        chunk is not None
        and chunk.get("id") == citation.chunk_id
        and chunk.get("doc_id") == citation.doc_id
        and (docs is None or doc is not None)
    )
    if chunk is None:
        return _rejection(
            citation,
            code="CHUNK_NOT_FOUND",
            reason="El chunk citado no existe",
            source_valid=False,
            integrity_valid=False,
            excerpt_valid=False,
            page_valid=False,
            section_valid=False,
            scope_valid=scope_valid,
            semantic_support=0.0,
            require_hash=require_hash,
        )
    if not source_valid:
        return _rejection(
            citation,
            code="SOURCE_MISMATCH",
            reason="El documento o chunk citado no coincide con la fuente persistida",
            source_valid=False,
            integrity_valid=False,
            excerpt_valid=False,
            page_valid=False,
            section_valid=False,
            scope_valid=scope_valid,
            semantic_support=0.0,
            require_hash=require_hash,
        )
    if not scope_valid:
        return _rejection(
            citation,
            code="SCOPE_VIOLATION",
            reason="La cita pertenece a un documento fuera del alcance autorizado",
            source_valid=True,
            integrity_valid=False,
            excerpt_valid=False,
            page_valid=False,
            section_valid=False,
            scope_valid=False,
            semantic_support=0.0,
            require_hash=require_hash,
        )
    if doc_title is not None and normalize(doc_title) != normalize(citation.doc_title):
        return _rejection(
            citation,
            code="TITLE_MISMATCH",
            reason="El título citado no coincide con el documento persistido",
            source_valid=False,
            integrity_valid=False,
            excerpt_valid=False,
            page_valid=False,
            section_valid=False,
            scope_valid=scope_valid,
            semantic_support=0.0,
            require_hash=require_hash,
        )
    if doc is not None:
        doc_sha = str(doc.get("sha256") or "")
        if citation.doc_sha256 and doc_sha and citation.doc_sha256 != doc_sha:
            return _rejection(
                citation,
                code="DOC_HASH_MISMATCH",
                reason="El SHA-256 del documento citado no coincide con el persistido",
                source_valid=True,
                integrity_valid=False,
                excerpt_valid=False,
                page_valid=False,
                section_valid=False,
                scope_valid=scope_valid,
                semantic_support=0.0,
                require_hash=require_hash,
            )

    raw_content = str(chunk.get("content", ""))
    content = normalize(raw_content)
    stored_hash = str(chunk.get("content_hash") or "")
    has_valid_stored_hash = bool(SHA256_HEX.fullmatch(stored_hash))
    calculated_hash = content_hash(raw_content)
    integrity_valid = True
    if require_hash:
        if not stored_hash:
            return _rejection(
                citation,
                code="HASH_MISSING",
                reason="El chunk no tiene hash SHA-256 persistido",
                source_valid=True,
                integrity_valid=False,
                excerpt_valid=False,
                page_valid=False,
                section_valid=False,
                scope_valid=scope_valid,
                semantic_support=0.0,
                require_hash=require_hash,
            )
        if not has_valid_stored_hash:
            return _rejection(
                citation,
                code="HASH_MALFORMED",
                reason="El hash persistido del chunk no es un SHA-256 válido",
                source_valid=True,
                integrity_valid=False,
                excerpt_valid=False,
                page_valid=False,
                section_valid=False,
                scope_valid=scope_valid,
                semantic_support=0.0,
                require_hash=require_hash,
            )
    if has_valid_stored_hash and calculated_hash != stored_hash:
        return _rejection(
            citation,
            code="HASH_MISMATCH",
            reason="El contenido del chunk no coincide con su hash SHA-256 persistido",
            source_valid=True,
            integrity_valid=False,
            excerpt_valid=False,
            page_valid=False,
            section_valid=False,
            scope_valid=scope_valid,
            semantic_support=0.0,
            require_hash=require_hash,
        )
    if citation.chunk_hash and (
        not has_valid_stored_hash or citation.chunk_hash != stored_hash
    ):
        return _rejection(
            citation,
            code="CITATION_HASH_MISMATCH",
            reason="El hash declarado en la cita no coincide con el hash persistido",
            source_valid=True,
            integrity_valid=False,
            excerpt_valid=False,
            page_valid=False,
            section_valid=False,
            scope_valid=scope_valid,
            semantic_support=0.0,
            require_hash=require_hash,
        )

    excerpt = normalize(citation.excerpt).strip("…").strip()
    support = _semantic_support(excerpt, content)
    if not excerpt:
        return _rejection(
            citation,
            code="EXCERPT_EMPTY",
            reason="La cita no contiene extracto verificable",
            source_valid=True,
            integrity_valid=integrity_valid,
            excerpt_valid=False,
            page_valid=False,
            section_valid=False,
            scope_valid=scope_valid,
            semantic_support=0.0,
            require_hash=require_hash,
        )
    if excerpt not in content:
        return _rejection(
            citation,
            code="EXCERPT_NOT_FOUND",
            reason="El extracto citado no existe literalmente en el chunk persistido",
            source_valid=True,
            integrity_valid=integrity_valid,
            excerpt_valid=False,
            page_valid=False,
            section_valid=False,
            scope_valid=scope_valid,
            semantic_support=support,
            require_hash=require_hash,
        )

    page_valid = True
    chunk_start = chunk.get("page_start")
    chunk_end = chunk.get("page_end")
    if (
        chunk_start is not None
        and chunk_end is not None
        and (
            citation.page_start is None
            or citation.page_end is None
            or int(citation.page_start) < 1
            or int(citation.page_end) < int(citation.page_start)
            or int(citation.page_start) < int(chunk_start)
            or int(citation.page_end) > int(chunk_end)
        )
    ):
        page_valid = False
    if not page_valid:
        return _rejection(
            citation,
            code="PAGE_OUT_OF_RANGE",
            reason="El rango de páginas citado no está contenido en el chunk persistido",
            source_valid=True,
            integrity_valid=integrity_valid,
            excerpt_valid=True,
            page_valid=False,
            section_valid=False,
            scope_valid=scope_valid,
            semantic_support=support,
            require_hash=require_hash,
        )

    section_valid = True
    chunk_section = chunk.get("section")
    if chunk_section and citation.chapter:
        section_valid = normalize(str(chunk_section)) == normalize(str(citation.chapter))
    if not section_valid:
        return _rejection(
            citation,
            code="SECTION_MISMATCH",
            reason="La sección citada no coincide con la sección del chunk",
            source_valid=True,
            integrity_valid=integrity_valid,
            excerpt_valid=True,
            page_valid=True,
            section_valid=False,
            scope_valid=scope_valid,
            semantic_support=support,
            require_hash=require_hash,
        )

    return CitationVerificationResult(
        citation_id=citation.citation_id,
        doc_id=citation.doc_id,
        chunk_id=citation.chunk_id,
        valid=True,
        source_valid=True,
        integrity_valid=integrity_valid,
        excerpt_valid=True,
        page_valid=True,
        section_valid=True,
        scope_valid=True,
        semantic_support=support,
        rejection_code=None,
        rejection_reason=None,
        verified_at=datetime.now(UTC).isoformat(),
        require_hash=require_hash,
        doc_version=citation.doc_version,
        source=citation.source,
    )


def validate_citation(
    citation: Citation, chunk: dict[str, Any] | None, doc_title: str | None = None
) -> bool:
    """Compatibilidad: valida sin exigir hash para fixtures sintéticos."""
    return verify_citation(
        citation, chunk, doc_title, require_hash=False
    ).valid


def verify_all(
    citations: list[Citation],
    chunk_map: dict[str, dict[str, Any]],
    docs: dict[str, dict[str, Any]],
    *,
    scope_ids: list[str] | None = None,
    require_hash: bool = True,
) -> tuple[list[Citation], list[str], list[CitationVerificationResult]]:
    valid: list[Citation] = []
    invalid: list[str] = []
    results: list[CitationVerificationResult] = []
    for citation in citations:
        chunk = chunk_map.get(citation.chunk_id)
        doc = docs.get(citation.doc_id)
        result = verify_citation(
            citation,
            chunk,
            doc.get("title") if doc else None,
            docs=docs,
            scope_ids=scope_ids,
            require_hash=require_hash,
        )
        results.append(result)
        if result.valid:
            valid.append(citation)
        else:
            citation.valid = False
            invalid.append(citation.citation_id)
    return valid, invalid, results


def validate_all(
    citations: list[Citation],
    chunk_map: dict[str, dict[str, Any]],
    docs: dict[str, dict[str, Any]],
) -> tuple[list[Citation], list[str]]:
    valid, invalid, _ = verify_all(
        citations, chunk_map, docs, require_hash=False
    )
    return valid, invalid


def extract_markers(text: str) -> list[str]:
    """Devuelve los identificadores CIT normalizados en orden de aparición.

    Acepta cualquier longitud de secuencia numérica (``CIT-1``…``CIT-999999``) y
    normaliza el prefijo a mayúsculas para que ``[cit-001]`` y ``[CIT-001]``
    resuelvan al mismo identificador. Un identificador con formato distinto de
    ``CIT-<dígitos>`` no se considera una cita.
    """
    markers: list[str] = []
    seen: set[str] = set()
    for match in MARKER.finditer(text):
        marker = f"CIT-{match.group(1).zfill(3)}"
        if marker not in seen:
            seen.add(marker)
            markers.append(marker)
    return markers


def filter_cited(
    answer: str, citations: list[Citation], invalid_markers: list[str]
) -> tuple[list[Citation], str]:
    """Selecciona las citas realmente referenciadas y neutraliza las no verificables.

    Regla de integridad: un marcador ``CIT`` que no corresponda a una cita
    **validada** (inexistente, fuera de la lista o marcada como inválida) se
    sustituye por ``[cita no verificada]`` en el texto y nunca se conserva como
    fuente. Si la respuesta no contiene marcadores, se devuelven las citas
    recuperadas para que el servicio pueda listarlas como fuentes; si contiene
    marcadores pero ninguno es válido, no se adjunta ninguna fuente (no se
    sustituyen citas inventadas por citas arbitrarias).
    """
    markers = extract_markers(answer)
    by_id = {citation.citation_id: citation for citation in citations}
    invalid = {marker.upper() for marker in invalid_markers}
    if not markers:
        return citations, answer
    selected: list[Citation] = []
    selected_ids: set[str] = set()
    for marker in markers:
        citation = by_id.get(marker)
        if (
            citation is not None
            and citation.valid
            and marker not in invalid
            and marker not in selected_ids
        ):
            selected.append(citation)
            selected_ids.add(marker)

    def _neutralize(match: re.Match[str]) -> str:
        marker = f"CIT-{match.group(1).zfill(3)}"
        return match.group(0) if marker in selected_ids else UNVERIFIED

    cleaned = MARKER.sub(_neutralize, answer)
    # Colapsa placeholders consecutivos producidos por listas de citas.
    cleaned = re.sub(
        rf"(?:{re.escape(UNVERIFIED)}[,\s]*)+",
        UNVERIFIED,
        cleaned,
    )
    return selected, cleaned
