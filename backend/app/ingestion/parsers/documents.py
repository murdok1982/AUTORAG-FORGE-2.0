"""Parsers EPUB, DOCX, TXT y Markdown."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from app.contracts import Block, ParsedAsset, ParsedDocument
from app.core.errors import AppError
from app.ingestion.parsers.base import ParseError


def _ext_from_media(media_type: str, fallback: str = "png") -> str:
    mapping = {
        "image/jpeg": "jpg",
        "image/jpg": "jpg",
        "image/png": "png",
        "image/gif": "gif",
        "image/webp": "webp",
        "image/svg+xml": "svg",
        "image/tiff": "tiff",
        "image/bmp": "bmp",
    }
    return mapping.get(media_type.lower(), fallback)


class EPUBParser:
    name = "epub"
    version = "ebooklib-v1"

    def parse(self, path: Path, *, original_name: str) -> ParsedDocument:
        try:
            import ebooklib
            from bs4 import BeautifulSoup
            from ebooklib import epub
        except ImportError as exc:  # pragma: no cover
            raise ParseError("ebooklib/beautifulsoup4 no están instalados") from exc

        try:
            book = epub.read_epub(str(path), options={"ignore_ncx": True})
        except Exception as exc:
            raise ParseError(f"EPUB inválido: {type(exc).__name__}") from exc

        def meta(name: str) -> str | None:
            try:
                values = book.get_metadata("DC", name)
            except Exception:  # pragma: no cover
                return None
            if values and values[0]:
                return str(values[0][0]).strip() or None
            return None

        title = meta("title") or Path(original_name).stem.replace("_", " ") or "Documento EPUB"
        author = meta("creator")
        language = meta("language")
        blocks: list[Block] = []
        warnings: list[str] = []
        order = 0

        spine_ids = [item[0] for item in getattr(book, "spine", []) if item and item[0]]
        documents = []
        for item_id in spine_ids:
            item = book.get_item_with_id(item_id)
            if item is not None:
                documents.append(item)
        if not documents:
            documents = list(book.get_items_of_type(ebooklib.ITEM_DOCUMENT))
        if not documents:
            raise ParseError("El EPUB no contiene documentos")

        for item in documents:
            try:
                soup = BeautifulSoup(item.get_content(), "html.parser")
            except Exception:  # pragma: no cover
                continue
            body = soup.body or soup
            for element in body.find_all(
                ["h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote", "pre", "table"]
            ):
                if element.find_parent(["p", "li", "blockquote", "table", "pre"]):
                    continue
                name = element.name.lower()
                if name == "table":
                    rows = []
                    for tr in element.find_all("tr"):
                        cells = [
                            cell.get_text(" ", strip=True) for cell in tr.find_all(["th", "td"])
                        ]
                        if any(cells):
                            rows.append(cells)
                    if rows:
                        width = max(len(row) for row in rows)
                        normalized = [row + [""] * (width - len(row)) for row in rows]
                        lines = ["| " + " | ".join(normalized[0]) + " |"]
                        lines.append("| " + " | ".join(["---"] * width) + " |")
                        lines.extend("| " + " | ".join(row) + " |" for row in normalized[1:])
                        blocks.append(Block(text="\n".join(lines), kind="table", order=order))
                        order += 1
                    continue
                text = element.get_text("\n", strip=True)
                if not text:
                    continue
                if name.startswith("h") and len(name) == 2 and name[1].isdigit():
                    blocks.append(
                        Block(text=text, kind="heading", level=int(name[1]), order=order)
                    )
                elif name == "pre":
                    blocks.append(Block(text=text, kind="code", order=order))
                elif name == "li":
                    blocks.append(Block(text=f"- {text}", kind="list", order=order))
                elif name == "blockquote":
                    blocks.append(Block(text=text, kind="paragraph", order=order))
                else:
                    blocks.append(Block(text=text, kind="paragraph", order=order))
                order += 1
            for image in body.find_all("img"):
                source = image.get("src", "")
                if source:
                    warnings.append(f"Imagen referenciada: {Path(source).name[:120]}")

        assets: list[ParsedAsset] = []
        seen: set[str] = set()
        try:
            image_items = list(book.get_items_of_type(ebooklib.ITEM_IMAGE))
        except Exception:  # pragma: no cover
            image_items = []
        for item in image_items[:200]:
            try:
                raw_data = item.get_content()
                data = raw_data.encode("utf-8") if isinstance(raw_data, str) else bytes(raw_data)
            except Exception:  # pragma: no cover
                continue
            if not data or len(data) > 10 * 1024 * 1024:
                continue
            digest = hashlib.sha256(data).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            media_type = str(getattr(item, "media_type", "") or "")
            ext = _ext_from_media(media_type, Path(item.get_name()).suffix.lstrip(".") or "png")
            assets.append(ParsedAsset(sha256=digest, data=data, ext=ext, kind="figure"))

        if not any(block.kind != "heading" for block in blocks):
            warnings.append("El EPUB no contiene texto sustancial")
        return ParsedDocument(
            title=title[:300],
            author=author,
            language=language,
            format="epub",
            page_count=max(1, sum(len(b.text) for b in blocks) // 3000 + 1),
            blocks=blocks,
            assets=assets,
            metadata={"source": "epub", "spine_items": len(documents)},
            warnings=warnings,
            parser_version=self.version,
        )


class DOCXParser:
    name = "docx"
    version = "python-docx-v1"

    def parse(self, path: Path, *, original_name: str) -> ParsedDocument:
        try:
            from docx import Document
            from docx.table import Table
            from docx.text.paragraph import Paragraph
        except ImportError as exc:  # pragma: no cover
            raise ParseError("python-docx no está instalado") from exc

        try:
            document = Document(str(path))
        except Exception as exc:
            raise ParseError(f"DOCX inválido: {type(exc).__name__}") from exc

        core = document.core_properties
        blocks: list[Block] = []
        order = 0
        body = document.element.body
        for child in body.iterchildren():
            tag = child.tag.split("}")[-1]
            if tag == "p":
                paragraph = Paragraph(child, document)
                text = paragraph.text.strip()
                if not text:
                    continue
                style = (paragraph.style.name if paragraph.style is not None else "") or ""
                lower = style.lower()
                if lower.startswith("heading") or lower == "title":
                    digits = "".join(ch for ch in style if ch.isdigit())
                    level = int(digits) if digits else (0 if lower == "title" else 1)
                    blocks.append(
                        Block(text=text, kind="heading", level=min(max(level, 1), 6), order=order)
                    )
                elif lower in {"quote", "intense quote"}:
                    blocks.append(Block(text=text, kind="paragraph", order=order))
                else:
                    blocks.append(Block(text=text, kind="paragraph", order=order))
                order += 1
            elif tag == "tbl":
                table = Table(child, document)
                rows: list[list[str]] = []
                for row in table.rows:
                    cells = [cell.text.replace("\n", " ").strip() for cell in row.cells]
                    if any(cells):
                        rows.append(cells)
                if rows:
                    width = max(len(row) for row in rows)
                    normalized = [row + [""] * (width - len(row)) for row in rows]
                    lines = ["| " + " | ".join(normalized[0]) + " |"]
                    lines.append("| " + " | ".join(["---"] * width) + " |")
                    lines.extend("| " + " | ".join(row) + " |" for row in normalized[1:])
                    blocks.append(Block(text="\n".join(lines), kind="table", order=order))
                    order += 1

        title = (core.title or "").strip()
        if not title:
            first_heading = next((b.text for b in blocks if b.kind == "heading"), "")
            title = first_heading or Path(original_name).stem.replace("_", " ")
        assets: list[ParsedAsset] = []
        seen: set[str] = set()
        try:
            relations = document.part.rels.values()
        except Exception:  # pragma: no cover
            relations = []
        for relation in relations:
            if "image" not in relation.reltype.lower():
                continue
            try:
                part = relation.target_part
                data = part.blob
            except Exception:  # pragma: no cover
                continue
            if not data or len(data) > 10 * 1024 * 1024:
                continue
            digest = hashlib.sha256(data).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            ext = Path(str(part.partname)).suffix.lstrip(".").lower() or "png"
            assets.append(ParsedAsset(sha256=digest, data=data, ext=ext, kind="figure"))

        warnings: list[str] = []
        if not any(b.kind != "heading" for b in blocks):
            warnings.append("El DOCX no contiene texto sustancial")
        return ParsedDocument(
            title=title[:300],
            author=(core.author or "").strip() or None,
            language=(core.language or "").strip() or None,
            format="docx",
            page_count=max(1, sum(len(b.text) for b in blocks) // 3000 + 1),
            blocks=blocks,
            assets=assets,
            metadata={"subject": core.subject or "", "keywords": core.keywords or ""},
            warnings=warnings,
            parser_version=self.version,
        )


class TextParser:
    name = "txt"
    version = "text-v1"

    def parse(self, path: Path, *, original_name: str) -> ParsedDocument:
        raw = path.read_bytes()
        text, encoding = _decode_text(raw)
        if not text.strip():
            raise ParseError("El archivo de texto está vacío")
        blocks: list[Block] = []
        order = 0
        for paragraph in re.split(r"\n\s*\n", text):
            paragraph = paragraph.strip()
            if not paragraph:
                continue
            lines = [line.strip() for line in paragraph.splitlines() if line.strip()]
            if len(lines) == 1 and _looks_heading(lines[0]):
                blocks.append(
                    Block(text=lines[0], kind="heading", level=1, order=order)
                )
            else:
                blocks.append(Block(text="\n".join(lines), kind="paragraph", order=order))
            order += 1
        if not blocks:
            blocks.append(Block(text=text.strip(), kind="paragraph", order=0))
        title = Path(original_name).stem.replace("_", " ").replace("-", " ").strip() or "Texto"
        first_heading = next((block.text for block in blocks if block.kind == "heading"), None)
        if first_heading:
            title = first_heading
        return ParsedDocument(
            title=title[:300],
            author=None,
            language=None,
            format="txt",
            page_count=max(1, len(text) // 3000 + 1),
            blocks=blocks,
            metadata={"encoding": encoding, "characters": len(text)},
            warnings=[],
            parser_version=self.version,
        )


class MarkdownParser:
    name = "md"
    version = "markdown-v1"

    def parse(self, path: Path, *, original_name: str) -> ParsedDocument:
        raw = path.read_bytes()
        text, encoding = _decode_text(raw)
        if not text.strip():
            raise ParseError("El archivo Markdown está vacío")
        blocks: list[Block] = []
        order = 0
        paragraph: list[str] = []
        in_code = False
        code_lines: list[str] = []
        formula_buffer: list[str] | None = None
        lines = text.splitlines()
        title: str | None = None

        def flush_paragraph() -> None:
            nonlocal paragraph, order
            if paragraph:
                content = "\n".join(paragraph).strip()
                if content:
                    blocks.append(Block(text=content, kind="paragraph", order=order))
                    order += 1
                paragraph = []

        index = 0
        while index < len(lines):
            line = lines[index]
            stripped = line.strip()
            if in_code:
                if stripped.startswith("```"):
                    blocks.append(
                        Block(text="\n".join(code_lines).strip(), kind="code", order=order)
                    )
                    order += 1
                    code_lines = []
                    in_code = False
                else:
                    code_lines.append(line)
                index += 1
                continue
            if formula_buffer is not None:
                if stripped.endswith("$$") and len(stripped) > 2:
                    formula_buffer.append(stripped[:-2])
                    blocks.append(
                        Block(text="\n".join(formula_buffer).strip(), kind="formula", order=order)
                    )
                    order += 1
                    formula_buffer = None
                elif stripped == "$$":
                    blocks.append(
                        Block(text="\n".join(formula_buffer).strip(), kind="formula", order=order)
                    )
                    order += 1
                    formula_buffer = None
                else:
                    formula_buffer.append(line)
                index += 1
                continue
            if stripped.startswith("```"):
                flush_paragraph()
                in_code = True
                index += 1
                continue
            if stripped.startswith("$$"):
                flush_paragraph()
                remainder = stripped[2:]
                if remainder.endswith("$$") and remainder:
                    blocks.append(
                        Block(text=remainder[:-2], kind="formula", order=order)
                    )
                    order += 1
                else:
                    formula_buffer = [remainder] if remainder else []
                index += 1
                continue
            heading = re.match(r"^(#{1,6})\s+(.+)$", stripped)
            if heading:
                flush_paragraph()
                level = len(heading.group(1))
                heading_text = heading.group(2).strip()
                if title is None and level == 1:
                    title = heading_text
                blocks.append(Block(text=heading_text, kind="heading", level=level, order=order))
                order += 1
                index += 1
                continue
            if stripped.startswith("|") and index + 1 < len(lines):
                separator = lines[index + 1].strip()
                if re.match(r"^\|?\s*:?-{2,}", separator):
                    flush_paragraph()
                    table_rows = [stripped]
                    index += 2
                    while index < len(lines) and lines[index].strip().startswith("|"):
                        table_rows.append(lines[index].strip())
                        index += 1
                    blocks.append(
                        Block(text="\n".join(table_rows), kind="table", order=order)
                    )
                    order += 1
                    continue
            if re.match(r"^([-*+]|\d+\.)\s+", stripped):
                paragraph.append(stripped)
                flush_paragraph()
                index += 1
                continue
            if not stripped:
                flush_paragraph()
            else:
                paragraph.append(stripped)
            index += 1
        if formula_buffer is not None:
            blocks.append(Block(text="\n".join(formula_buffer), kind="formula", order=order))
            order += 1
        if in_code and code_lines:
            blocks.append(Block(text="\n".join(code_lines), kind="code", order=order))
            order += 1
        flush_paragraph()
        if not blocks:
            blocks.append(Block(text=text.strip(), kind="paragraph", order=0))
        title = title or Path(original_name).stem.replace("_", " ").replace("-", " ")
        return ParsedDocument(
            title=title[:300],
            author=None,
            language=None,
            format="md",
            page_count=max(1, len(text) // 3000 + 1),
            blocks=blocks,
            metadata={"encoding": encoding, "characters": len(text)},
            warnings=[],
            parser_version=self.version,
        )


def _decode_text(raw: bytes) -> tuple[str, str]:
    try:
        from charset_normalizer import from_bytes

        best = from_bytes(raw).best()
        if best is not None:
            return str(best), best.encoding or "utf-8"
    except Exception:  # pragma: no cover
        pass
    for encoding in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8-replace"


def _looks_heading(line: str) -> bool:
    if not line or len(line) > 90:
        return False
    if line.endswith((".", ":", ";", ",")):
        return False
    letters = [ch for ch in line if ch.isalpha()]
    if not letters:
        return False
    uppercase_ratio = sum(1 for ch in letters if ch.isupper()) / len(letters)
    return uppercase_ratio > 0.7


class ParseFailure(AppError):
    code = "PARSE_ERROR"
    status_code = 422
    message = "Documento no interpretable"


__all__ = ["Any", "DOCXParser", "EPUBParser", "MarkdownParser", "ParseFailure", "TextParser"]
