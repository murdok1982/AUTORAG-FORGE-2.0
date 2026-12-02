"""Selección adaptativa de estrategia de chunking (ENGINE 02).

El tamaño de chunk no es universal: depende del formato, de la estructura, de la
densidad del texto y del presupuesto de contexto del modelo. Esta política es
determinista, explicable y queda grabada en ``chunking_version`` de cada chunk,
de modo que cualquier resultado es reproducible y auditable.

No afirma mejoras no medidas: cada perfil declara su motivo y puede compararse
experimentalmente con el Evaluation Lab.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.contracts import ParsedDocument
from app.pipeline.chunking import CHUNKING_VERSION, Chunker

TABULAR_FORMATS = frozenset({"csv", "xlsx"})
STRUCTURED_FORMATS = frozenset({"json", "xml"})
PROSE_FORMATS = frozenset({"md", "html", "docx", "epub", "pptx"})
COMPACT_BUDGET = 4096


@dataclass(frozen=True)
class ChunkingProfile:
    name: str
    max_chars: int
    overlap: int
    reason: str
    version: str

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "max_chars": self.max_chars,
            "overlap": self.overlap,
            "reason": self.reason,
            "version": self.version,
        }


def _version(name: str, max_chars: int) -> str:
    return f"adaptive-v1:{name}:{max_chars}"


def select_profile(
    parsed: ParsedDocument,
    *,
    context_budget: int = 8192,
    embedding_model: str | None = None,
) -> ChunkingProfile:
    """Elige un perfil de chunking con justificación explícita."""
    fmt = (parsed.format or "").lower()
    texts = [block.text for block in parsed.blocks if block.kind != "heading" and block.text]
    avg_block = sum(len(text) for text in texts) / len(texts) if texts else 0
    if fmt in TABULAR_FORMATS:
        profile = ChunkingProfile(
            "tabular",
            1800,
            0,
            "formato tabular: fragmentos cortos sin solape para no mezclar filas",
            _version("tabular", 1800),
        )
    elif fmt in STRUCTURED_FORMATS:
        profile = ChunkingProfile(
            "structured",
            1600,
            0,
            "JSON/XML: claves y valores agrupados sin solape",
            _version("structured", 1600),
        )
    elif fmt in PROSE_FORMATS:
        profile = ChunkingProfile(
            "prose",
            2200,
            300,
            "prosa estructurada: preserva secciones y encabezados",
            _version("prose", 2200),
        )
    elif avg_block > 600:
        profile = ChunkingProfile(
            "long-form",
            3000,
            500,
            "bloques largos y densos: ventanas amplias con solape",
            _version("long-form", 3000),
        )
    else:
        profile = ChunkingProfile(
            "balanced",
            Chunker().max_chars,
            Chunker().overlap,
            "texto general: equilibrio entre contexto y precisión",
            _version("balanced", Chunker().max_chars),
        )
    if context_budget and context_budget < COMPACT_BUDGET:
        capped = min(profile.max_chars, 1400)
        profile = ChunkingProfile(
            "compact",
            capped,
            min(profile.overlap, 200),
            f"presupuesto de contexto {context_budget} tokens: fragmentos compactos",
            _version("compact", capped),
        )
    return profile


def build_chunker(
    parsed: ParsedDocument,
    *,
    context_budget: int = 8192,
    embedding_model: str | None = None,
) -> tuple[Chunker, ChunkingProfile]:
    profile = select_profile(
        parsed, context_budget=context_budget, embedding_model=embedding_model
    )
    chunker = Chunker(
        max_chars=profile.max_chars,
        overlap=profile.overlap,
        version=profile.version,
    )
    return chunker, profile


__all__ = ["CHUNKING_VERSION", "ChunkingProfile", "build_chunker", "select_profile"]
