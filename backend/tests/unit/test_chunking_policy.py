from __future__ import annotations

from app.contracts import Block, ParsedDocument
from app.pipeline.chunking import Chunker
from app.pipeline.chunking_policy import build_chunker, select_profile


def document(fmt: str, blocks: list[Block]) -> ParsedDocument:
    return ParsedDocument(
        title="Doc",
        author=None,
        language="es",
        format=fmt,
        page_count=1,
        blocks=blocks,
    )


def test_tabular_formats_use_short_no_overlap_profile() -> None:
    parsed = document("xlsx", [Block(text="a|b", kind="table")])
    profile = select_profile(parsed)
    assert profile.name == "tabular"
    assert profile.overlap == 0
    assert profile.max_chars == 1800
    assert parsed.format in {"csv", "xlsx"}


def test_structured_formats_use_structured_profile() -> None:
    profile = select_profile(document("json", [Block(text="k: v", kind="paragraph")]))
    assert profile.name == "structured"
    assert profile.overlap == 0


def test_prose_formats_use_prose_profile() -> None:
    for fmt in ("md", "html", "docx", "epub"):
        profile = select_profile(document(fmt, [Block(text="texto", kind="paragraph")]))
        assert profile.name == "prose", fmt
        assert profile.overlap == 300


def test_dense_text_uses_long_form_profile() -> None:
    parsed = document("txt", [Block(text="x" * 900, kind="paragraph")])
    profile = select_profile(parsed)
    assert profile.name == "long-form"
    assert profile.max_chars == 3000


def test_short_text_uses_balanced_profile() -> None:
    parsed = document("txt", [Block(text="texto breve", kind="paragraph")])
    profile = select_profile(parsed)
    assert profile.name == "balanced"


def test_small_context_budget_forces_compact_profile() -> None:
    parsed = document("md", [Block(text="texto", kind="paragraph")])
    profile = select_profile(parsed, context_budget=2048)
    assert profile.name == "compact"
    assert profile.max_chars <= 1400
    assert profile.overlap <= 200
    assert "presupuesto" in profile.reason


def test_build_chunker_applies_profile_to_chunker() -> None:
    parsed = document("csv", [Block(text="a|b", kind="table")])
    chunker, profile = build_chunker(parsed)
    assert isinstance(chunker, Chunker)
    assert chunker.max_chars == profile.max_chars
    assert chunker.overlap == profile.overlap
    assert chunker.version == profile.version
    assert profile.version.startswith("adaptive-v1:")


def test_profile_is_serializable() -> None:
    profile = select_profile(document("txt", [Block(text="texto", kind="paragraph")]))
    payload = profile.to_dict()
    assert set(payload) == {"name", "max_chars", "overlap", "reason", "version"}
    assert isinstance(payload["version"], str)
