"""Registro extensible de parsers por formato detectado."""

from __future__ import annotations

from app.ingestion.parsers.base import Parser
from app.ingestion.parsers.documents import DOCXParser, EPUBParser, MarkdownParser, TextParser
from app.ingestion.parsers.pdf import PDFParser
from app.ingestion.parsers.structured import (
    CSVParser,
    HTMLParser,
    JSONParser,
    PPTXParser,
    XLSXParser,
    XMLParser,
)

PARSERS: dict[str, type[Parser]] = {
    "pdf": PDFParser,
    "epub": EPUBParser,
    "docx": DOCXParser,
    "xlsx": XLSXParser,
    "pptx": PPTXParser,
    "txt": TextParser,
    "md": MarkdownParser,
    "html": HTMLParser,
    "csv": CSVParser,
    "json": JSONParser,
    "xml": XMLParser,
}


def get_parser(fmt: str) -> Parser:
    parser_class = PARSERS.get(fmt)
    if parser_class is None:
        raise ValueError(f"Formato sin parser: {fmt}")
    return parser_class()


def supported_formats() -> list[str]:
    return sorted(PARSERS)


def parser_manifest() -> list[dict[str, str]]:
    """Describe cada parser registrado con su identificador y versión."""
    return [
        {"format": fmt, "name": cls.name, "version": cls.version}
        for fmt, cls in sorted(PARSERS.items())
    ]
