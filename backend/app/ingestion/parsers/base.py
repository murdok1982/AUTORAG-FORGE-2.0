"""Base de parsers documentales."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from app.contracts import ParsedDocument
from app.core.errors import AppError


class ParseError(AppError):
    code = "PARSE_ERROR"
    status_code = 422
    message = "No se pudo interpretar el documento"


class Parser(Protocol):
    name: str
    version: str

    def parse(self, path: Path, *, original_name: str) -> ParsedDocument: ...


def virtual_page(char_offset: int, page_size: int = 3000) -> int:
    return char_offset // page_size + 1
