"""Registro de parsers por formato detectado."""

from __future__ import annotations

from app.ingestion.parsers.base import Parser
from app.ingestion.parsers.documents import DOCXParser, EPUBParser, MarkdownParser, TextParser
from app.ingestion.parsers.pdf import PDFParser


def get_parser(fmt: str) -> Parser:
    parsers: dict[str, Parser] = {
        "pdf": PDFParser(),
        "epub": EPUBParser(),
        "docx": DOCXParser(),
        "txt": TextParser(),
        "md": MarkdownParser(),
    }
    parser = parsers.get(fmt)
    if parser is None:
        raise ValueError(f"Formato sin parser: {fmt}")
    return parser


def supported_formats() -> list[str]:
    return ["pdf", "epub", "docx", "txt", "md"]
