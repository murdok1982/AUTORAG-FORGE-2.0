from __future__ import annotations

import hashlib

from app.contracts import Block, ParsedDocument
from app.pipeline.chunking import Chunker


def _document(blocks: list[Block], pages: int = 3) -> ParsedDocument:
    return ParsedDocument(
        title="Documento de prueba",
        author="Autor",
        language="es",
        format="txt",
        page_count=pages,
        blocks=blocks,
        parser_version="test-v1",
    )


def test_provenance_fields_complete() -> None:
    document = _document(
        [
            Block(text="Capítulo uno", kind="heading", level=1, page=1),
            Block(
                text="Primer párrafo con contenido suficiente para el chunk.",
                kind="paragraph",
                page=1,
            ),
            Block(text="| a | b |\n| --- | --- |\n| 1 | 2 |", kind="table", page=2),
        ]
    )
    result = Chunker().chunk("doc_test", document)
    assert len(result.chunks) >= 2
    for chunk in result.chunks:
        assert chunk.id.startswith("chk_")
        assert chunk.doc_id == "doc_test"
        assert chunk.content_hash == hashlib.sha256(chunk.content.encode()).hexdigest()
        assert chunk.char_end >= chunk.char_start
        assert chunk.token_count > 0
        assert chunk.chunking_version
        assert chunk.parser_version == "test-v1"
    table = next(chunk for chunk in result.chunks if chunk.chunk_type == "table")
    assert table.content.startswith("| a | b |")
    assert len(result.chapters) == 1
    assert result.chapters[0].title == "Capítulo uno"


def test_table_and_formula_are_indivisible() -> None:
    big_table = "| " + " | ".join(f"col{i}" for i in range(30)) + " |\n" + "| x |" * 100
    formula = "\\int_0^1 f(x) dx = 1"
    document = _document(
        [
            Block(text=big_table, kind="table", page=1),
            Block(text=formula, kind="formula", page=1),
        ]
    )
    chunks = Chunker(max_chars=200).chunk("doc_t", document).chunks
    assert any(chunk.chunk_type == "table" and chunk.content == big_table for chunk in chunks)
    assert any(chunk.chunk_type == "formula" and chunk.content == formula for chunk in chunks)


def test_long_paragraph_splits_with_overlap() -> None:
    sentence = "La recuperación híbrida combina evidencia léxica y vectorial. "
    text = sentence * 120
    document = _document([Block(text=text, kind="paragraph", page=None)], pages=10)
    chunks = Chunker(max_chars=1000, overlap=150).chunk("doc_long", document).chunks
    assert len(chunks) > 1
    for chunk in chunks:
        assert len(chunk.content) <= 1000 + 50
        assert chunk.page_start is not None
    assert chunks[1].char_start < chunks[0].char_end


def test_deterministic_ids() -> None:
    document = _document(
        [Block(text="Contenido estable para el documento.", kind="paragraph", page=1)]
    )
    first = Chunker().chunk("doc_same", document).chunks
    second = Chunker().chunk("doc_same", document).chunks
    assert [chunk.id for chunk in first] == [chunk.id for chunk in second]


def test_heading_hierarchy_assigns_sections() -> None:
    document = _document(
        [
            Block(text="Título", kind="heading", level=1, page=1),
            Block(text="Sección A", kind="heading", level=2, page=1),
            Block(text="Texto de la sección A con suficiente longitud.", kind="paragraph", page=1),
        ]
    )
    chunks = Chunker().chunk("doc_h", document).chunks
    assert chunks[-1].section == "Título › Sección A"


def test_short_blocks_are_merged() -> None:
    document = _document(
        [
            Block(text="Uno.", kind="paragraph", page=1),
            Block(text="Dos.", kind="paragraph", page=1),
            Block(text="Tres.", kind="paragraph", page=1),
        ]
    )
    chunks = Chunker().chunk("doc_s", document).chunks
    assert len(chunks) == 1
    assert "Uno." in chunks[0].content and "Tres." in chunks[0].content


def test_virtual_pages_for_text_formats() -> None:
    text = "frase de relleno con contenido. " * 400
    document = _document([Block(text=text, kind="paragraph", page=None)], pages=10)
    chunks = Chunker(max_chars=800, overlap=0).chunk("doc_p", document).chunks
    assert chunks[0].page_start == 1
    assert chunks[-1].page_end and chunks[-1].page_end > 1


def test_empty_document_yields_no_chunks() -> None:
    assert Chunker().chunk("doc_empty", _document([])).chunks == []
