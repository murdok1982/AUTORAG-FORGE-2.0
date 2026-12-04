"""Contratos de dominio compartidos entre motores."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

BlockKind = Literal["heading", "paragraph", "table", "formula", "figure", "list", "code"]


@dataclass
class ParsedAsset:
    sha256: str
    data: bytes
    ext: str
    page: int | None = None
    kind: str = "figure"
    width: int | None = None
    height: int | None = None
    ocr_text: str | None = None
    vision_description: str | None = None
    vision_model: str | None = None


@dataclass
class Block:
    text: str
    kind: BlockKind
    page: int | None = None
    level: int = 0
    order: int = 0
    bbox: tuple[float, float, float, float] | None = None
    asset_sha: str | None = None
    ocr_confidence: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "kind": self.kind,
            "page": self.page,
            "level": self.level,
            "order": self.order,
            "bbox": list(self.bbox) if self.bbox else None,
            "asset_sha": self.asset_sha,
            "ocr_confidence": self.ocr_confidence,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Block:
        bbox = data.get("bbox")
        return cls(
            text=str(data.get("text", "")),
            kind=data.get("kind", "paragraph"),
            page=data.get("page"),
            level=int(data.get("level", 0) or 0),
            order=int(data.get("order", 0) or 0),
            bbox=(float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))
            if bbox
            else None,
            asset_sha=data.get("asset_sha"),
            ocr_confidence=data.get("ocr_confidence"),
        )


@dataclass
class ParsedDocument:
    title: str
    author: str | None
    language: str | None
    format: str
    page_count: int
    blocks: list[Block] = field(default_factory=list)
    assets: list[ParsedAsset] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    parser_version: str = "v1"

    def to_dict(self) -> dict[str, Any]:
        import base64

        return {
            "title": self.title,
            "author": self.author,
            "language": self.language,
            "format": self.format,
            "page_count": self.page_count,
            "blocks": [block.to_dict() for block in self.blocks],
            "assets": [
                {
                    "sha256": asset.sha256,
                    "data": base64.b64encode(asset.data).decode("ascii"),
                    "ext": asset.ext,
                    "page": asset.page,
                    "kind": asset.kind,
                    "width": asset.width,
                    "height": asset.height,
                    "ocr_text": asset.ocr_text,
                    "vision_description": asset.vision_description,
                    "vision_model": asset.vision_model,
                }
                for asset in self.assets
            ],
            "metadata": self.metadata,
            "warnings": self.warnings,
            "parser_version": self.parser_version,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ParsedDocument:
        import base64

        return cls(
            title=str(data.get("title", "Documento")),
            author=data.get("author"),
            language=data.get("language"),
            format=str(data.get("format", "txt")),
            page_count=int(data.get("page_count", 0) or 0),
            blocks=[Block.from_dict(block) for block in data.get("blocks", [])],
            assets=[
                ParsedAsset(
                    sha256=asset["sha256"],
                    data=base64.b64decode(asset.get("data", "")),
                    ext=asset.get("ext", "png"),
                    page=asset.get("page"),
                    kind=asset.get("kind", "figure"),
                    width=asset.get("width"),
                    height=asset.get("height"),
                    ocr_text=asset.get("ocr_text"),
                    vision_description=asset.get("vision_description"),
                    vision_model=asset.get("vision_model"),
                )
                for asset in data.get("assets", [])
            ],
            metadata=dict(data.get("metadata", {})),
            warnings=list(data.get("warnings", [])),
            parser_version=str(data.get("parser_version", "v1")),
        )


@dataclass
class ChunkData:
    id: str
    doc_id: str
    version: int
    chapter_id: str | None
    section: str | None
    page_start: int | None
    page_end: int | None
    chunk_type: str
    char_start: int
    char_end: int
    token_count: int
    content_hash: str
    parser_version: str
    chunking_version: str
    ordinal: int
    content: str

    def to_row(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "doc_id": self.doc_id,
            "version": self.version,
            "chapter_id": self.chapter_id,
            "section": self.section,
            "page_start": self.page_start,
            "page_end": self.page_end,
            "chunk_type": self.chunk_type,
            "char_start": self.char_start,
            "char_end": self.char_end,
            "token_count": self.token_count,
            "content_hash": self.content_hash,
            "parser_version": self.parser_version,
            "chunking_version": self.chunking_version,
            "ordinal": self.ordinal,
            "content": self.content,
        }


@dataclass
class Citation:
    citation_id: str
    doc_id: str
    doc_title: str
    chapter: str | None
    page_start: int | None
    page_end: int | None
    chunk_id: str
    excerpt: str
    score: float = 0.0
    valid: bool = True
    chunk_hash: str | None = None
    doc_sha256: str | None = None
    doc_version: int | None = None
    source: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "citation_id": self.citation_id,
            "doc_id": self.doc_id,
            "doc_title": self.doc_title,
            "chapter": self.chapter,
            "page_start": self.page_start,
            "page_end": self.page_end,
            "chunk_id": self.chunk_id,
            "chunk_hash": self.chunk_hash,
            "doc_sha256": self.doc_sha256,
            "doc_version": self.doc_version,
            "source": self.source,
            "excerpt": self.excerpt,
            "score": round(self.score, 4),
            "valid": self.valid,
        }


@dataclass
class CitationVerificationResult:
    """Resultado auditable de la verificación de una cita.

    ``integrity_valid`` (SHA-256 del fragmento) y ``semantic_support`` (apoyo
    léxico del extracto sobre la evidencia) son propiedades distintas: una cita
    puede ser criptográficamente íntegra y no demostrar la conclusión.
    """

    citation_id: str
    doc_id: str
    chunk_id: str
    valid: bool
    source_valid: bool
    integrity_valid: bool
    excerpt_valid: bool
    page_valid: bool
    section_valid: bool
    scope_valid: bool
    semantic_support: float
    rejection_code: str | None
    rejection_reason: str | None
    verified_at: str
    require_hash: bool = True
    doc_version: int | None = None
    source: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "citation_id": self.citation_id,
            "doc_id": self.doc_id,
            "chunk_id": self.chunk_id,
            "valid": self.valid,
            "source_valid": self.source_valid,
            "integrity_valid": self.integrity_valid,
            "excerpt_valid": self.excerpt_valid,
            "page_valid": self.page_valid,
            "section_valid": self.section_valid,
            "scope_valid": self.scope_valid,
            "semantic_support": round(self.semantic_support, 4),
            "rejection_code": self.rejection_code,
            "rejection_reason": self.rejection_reason,
            "verified_at": self.verified_at,
            "require_hash": self.require_hash,
            "doc_version": self.doc_version,
            "source": self.source,
        }


@dataclass
class RetrievedChunk:
    chunk: dict[str, Any]
    score: float
    source: str
    rank: int = 0


@dataclass
class ChatAnswer:
    answer: str
    engine: str
    citations: list[Citation]
    retrieval: dict[str, Any]
    limitations: list[str]
    model: str | None = None
    latency_ms: float = 0.0
    coverage: float = 0.0
    message_id: str | None = None
    conversation_id: str | None = None
    claims: list[dict[str, Any]] = field(default_factory=list)
    claim_summary: dict[str, Any] = field(default_factory=dict)
    agents: dict[str, Any] = field(default_factory=dict)
    citation_verification: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "message_id": self.message_id,
            "conversation_id": self.conversation_id,
            "answer": self.answer,
            "answer_engine": self.engine,
            "model": self.model,
            "citations": [citation.to_dict() for citation in self.citations],
            "citation_verification": self.citation_verification,
            "claims": self.claims,
            "claim_summary": self.claim_summary,
            "agents": self.agents,
            "retrieval": self.retrieval,
            "limitations": self.limitations,
            "latency_ms": self.latency_ms,
            "coverage": self.coverage,
        }
