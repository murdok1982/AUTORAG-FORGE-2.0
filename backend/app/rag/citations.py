"""Construcción, validación y verificación estricta de citas."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from app.contracts import Citation

MARKER = re.compile(r"\[?(CIT-\d{3})\]?")
WHITESPACE = re.compile(r"\s+")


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
            )
        )
    return citations


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate_citation(
    citation: Citation, chunk: dict[str, Any] | None, doc_title: str | None = None
) -> bool:
    if chunk is None:
        return False
    if citation.doc_id != chunk.get("doc_id"):
        return False
    if citation.chunk_id != chunk.get("id"):
        return False
    content = normalize(str(chunk.get("content", "")))
    excerpt = normalize(citation.excerpt).strip("…").strip()
    if not excerpt:
        return False
    if excerpt not in content:
        return False
    # Integridad del fragmento: el hash declarado debe coincidir con el texto
    # actual y con el hash persistido durante el chunking. Los fixtures
    # sintéticos sin hash SHA-256 real se omiten para no fingir integridad.
    stored_hash = chunk.get("content_hash")
    stored_hash = str(stored_hash) if stored_hash else ""
    if re.fullmatch(r"[0-9a-f]{64}", stored_hash) and (
        content_hash(str(chunk.get("content", ""))) != stored_hash
    ):
        return False
    if citation.chunk_hash and (
        not stored_hash or citation.chunk_hash != str(stored_hash)
    ):
        return False
    if doc_title is not None and normalize(doc_title) != normalize(citation.doc_title):
        return False
    if (
        citation.page_start is not None
        and chunk.get("page_start") is not None
        and citation.page_start < int(chunk["page_start"])
    ):
        return False
    return not (
        citation.page_end is not None
        and chunk.get("page_end") is not None
        and citation.page_end > int(chunk["page_end"])
    )


def validate_all(
    citations: list[Citation],
    chunk_map: dict[str, dict[str, Any]],
    docs: dict[str, dict[str, Any]],
) -> tuple[list[Citation], list[str]]:
    valid: list[Citation] = []
    invalid: list[str] = []
    for citation in citations:
        chunk = chunk_map.get(citation.chunk_id)
        doc = docs.get(citation.doc_id)
        if validate_citation(citation, chunk, doc.get("title") if doc else None):
            valid.append(citation)
        else:
            citation.valid = False
            invalid.append(citation.citation_id)
    return valid, invalid


def extract_markers(text: str) -> list[str]:
    return MARKER.findall(text)


def filter_cited(
    answer: str, citations: list[Citation], invalid_markers: list[str]
) -> tuple[list[Citation], str]:
    markers = extract_markers(answer)
    if not markers:
        return citations, answer
    by_id = {citation.citation_id: citation for citation in citations}
    selected: list[Citation] = []
    seen: set[str] = set()
    for marker in markers:
        if marker in invalid_markers:
            continue
        citation = by_id.get(marker)
        if citation and marker not in seen:
            selected.append(citation)
            seen.add(marker)
    cleaned = answer
    for marker in invalid_markers:
        cleaned = cleaned.replace(f"[{marker}]", "[cita no verificada]")
        cleaned = cleaned.replace(marker, "[cita no verificada]")
    return (selected or citations), cleaned
