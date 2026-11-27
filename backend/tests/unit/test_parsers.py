from __future__ import annotations

from pathlib import Path

import pytest

from app.ingestion.parsers.documents import DOCXParser, EPUBParser, MarkdownParser, TextParser
from app.ingestion.parsers.pdf import PDFParser


def _text(document) -> str:
    return "\n".join(block.text for block in document.blocks)


def test_pdf_digital(fixtures: dict[str, Path]) -> None:
    parsed = PDFParser().parse(fixtures["pdf"], original_name="sample.pdf")
    assert parsed.page_count == 3
    assert "Local Knowledge Intelligence Handbook" in parsed.title
    assert parsed.author == "AutoRAG Fixtures"
    text = _text(parsed).upper()
    assert "HYBRID RETRIEVAL" in text
    assert "KNOWLEDGE GRAPHS" in text
    assert any(block.kind == "heading" for block in parsed.blocks)
    assert all(block.page for block in parsed.blocks)


def test_epub(fixtures: dict[str, Path]) -> None:
    parsed = EPUBParser().parse(fixtures["epub"], original_name="sample.epub")
    assert parsed.title == "Connected Knowledge"
    assert parsed.author == "Ada Documental"
    assert parsed.language == "es"
    text = _text(parsed)
    assert "biblioteca privada" in text
    assert any(block.kind == "table" for block in parsed.blocks)
    assert parsed.assets and parsed.assets[0].sha256


def test_docx(fixtures: dict[str, Path]) -> None:
    parsed = DOCXParser().parse(fixtures["docx"], original_name="sample.docx")
    assert "Manual de evaluación" in parsed.title
    assert parsed.author == "Equipo QA"
    text = _text(parsed)
    assert "Recall" in text
    assert any(block.kind == "table" for block in parsed.blocks)
    assert any(block.kind == "heading" for block in parsed.blocks)


def test_txt(fixtures: dict[str, Path]) -> None:
    parsed = TextParser().parse(fixtures["txt"], original_name="sample.txt")
    assert "conocimiento" in parsed.title.lower()
    text = _text(parsed)
    assert "inteligencia documental local" in text
    assert parsed.metadata["encoding"]


def test_markdown(fixtures: dict[str, Path]) -> None:
    parsed = MarkdownParser().parse(fixtures["md"], original_name="sample.md")
    assert parsed.title == "Arquitectura de conocimiento"
    assert any(block.kind == "heading" and block.level == 1 for block in parsed.blocks)
    assert any(block.kind == "table" for block in parsed.blocks)
    assert any(block.kind == "formula" for block in parsed.blocks)


def test_parser_rejects_empty(tmp_path: Path) -> None:
    empty = tmp_path / "empty.txt"
    empty.write_text("", encoding="utf-8")
    from app.ingestion.parsers.base import ParseError

    with pytest.raises(ParseError):
        TextParser().parse(empty, original_name="empty.txt")


def test_pdf_metadata_stable(fixtures: dict[str, Path]) -> None:
    first = PDFParser().parse(fixtures["pdf"], original_name="sample.pdf")
    second = PDFParser().parse(fixtures["pdf"], original_name="sample.pdf")
    assert [b.text for b in first.blocks] == [b.text for b in second.blocks]
