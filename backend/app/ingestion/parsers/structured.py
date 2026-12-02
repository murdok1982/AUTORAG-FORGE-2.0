"""Parsers de documentos estructurados y ofimáticos.

Formatos soportados sin dependencias nuevas:

* HTML local (BeautifulSoup, ya instalado).
* CSV (``csv`` de la stdlib).
* JSON (``json`` de la stdlib).
* XML (``defusedxml``, ya instalado; sin entidades ni DTD).
* XLSX (contenedor ZIP + XML de hoja de cálculo, leído con ``zipfile``).
* PPTX (contenedor ZIP + XML de diapositivas).

Todos los parsers son de solo lectura, aplican límites de tamaño/estructura y
conservan procedencia (página virtual o índice de hoja/diapositiva). No
ejecutan macros, fórmulas ni contenido activo.
"""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from app.contracts import Block, ParsedDocument
from app.ingestion.parsers.base import ParseError, virtual_page

MAX_STRUCTURED_BYTES = 32 * 1024 * 1024
MAX_BLOCKS = 20_000
MAX_TABLE_ROWS = 5_000
MAX_TABLE_COLS = 64
MAX_CELL_CHARS = 2_000
MAX_XML_DEPTH = 40

NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "rel": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pkg": "http://schemas.openxmlformats.org/package/2006/relationships",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
}


def _decode_text(path: Path) -> str:
    raw = path.read_bytes()
    if len(raw) > MAX_STRUCTURED_BYTES:
        raise ParseError("El documento estructurado excede el límite de 32 MB")
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ParseError("Codificación de texto no reconocida")


def _title(original_name: str, fallback: str) -> str:
    return Path(original_name).stem.replace("_", " ").strip() or fallback


def _table_block(rows: list[list[str]], *, order: int, page: int | None) -> Block:
    width = max(len(row) for row in rows)
    normalized = [row + [""] * (width - len(row)) for row in rows]
    lines = ["| " + " | ".join(normalized[0]) + " |"]
    lines.append("| " + " | ".join(["---"] * width) + " |")
    lines.extend("| " + " | ".join(row) + " |" for row in normalized[1:])
    return Block(text="\n".join(lines), kind="table", order=order, page=page)


def _paragraph_blocks(lines: list[str], *, order: int, page: int | None = None) -> list[Block]:
    blocks: list[Block] = []
    buffer: list[str] = []
    for line in lines:
        if len("\n".join(buffer)) + len(line) > 3000 and buffer:
            blocks.append(
                Block(text="\n".join(buffer), kind="paragraph", order=order, page=page)
            )
            order += 1
            buffer = []
        buffer.append(line)
        if len(blocks) >= MAX_BLOCKS:
            break
    if buffer:
        blocks.append(Block(text="\n".join(buffer), kind="paragraph", order=order, page=page))
    return blocks


class HTMLParser:
    name = "html"
    version = "bs4-html-v1"

    def parse(self, path: Path, *, original_name: str) -> ParsedDocument:
        from bs4 import BeautifulSoup

        raw = _decode_text(path)
        try:
            soup = BeautifulSoup(raw, "html.parser")
        except Exception as exc:  # pragma: no cover
            raise ParseError(f"HTML inválido: {type(exc).__name__}") from exc
        for tag in soup(["script", "style", "noscript", "iframe", "object", "embed", "form"]):
            tag.decompose()
        body = soup.body or soup
        title_tag = soup.find("title")
        title = (
            title_tag.get_text(" ", strip=True) if title_tag else None
        ) or _title(original_name, "Documento HTML")
        blocks: list[Block] = []
        order = 0
        page = 1
        char_total = 0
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
                        cell.get_text(" ", strip=True)[:MAX_CELL_CHARS]
                        for cell in tr.find_all(["th", "td"])
                    ]
                    if any(cells):
                        rows.append(cells)
                    if len(rows) >= MAX_TABLE_ROWS:
                        break
                if rows:
                    blocks.append(_table_block(rows, order=order, page=page))
                    order += 1
                    char_total += sum(len(cell) for row in rows for cell in row)
                    page = virtual_page(char_total)
                continue
            if name == "pre":
                text = element.get_text("\n", strip=True)
            else:
                text = re.sub(r"\s+", " ", element.get_text(" ", strip=True))
            if not text:
                continue
            char_total += len(text)
            page = virtual_page(char_total)
            if name.startswith("h") and len(name) == 2 and name[1].isdigit():
                blocks.append(
                    Block(
                        text=text,
                        kind="heading",
                        level=int(name[1]),
                        order=order,
                        page=page,
                    )
                )
            elif name == "pre":
                blocks.append(Block(text=text, kind="code", order=order, page=page))
            elif name == "li":
                blocks.append(Block(text=f"- {text}", kind="list", order=order, page=page))
            else:
                blocks.append(Block(text=text, kind="paragraph", order=order, page=page))
            order += 1
            if order >= MAX_BLOCKS:
                break
        if not blocks:
            text = body.get_text("\n", strip=True)
            if not text:
                raise ParseError("El HTML no contiene texto extraíble")
            blocks = _paragraph_blocks(text.splitlines(), order=0)
        raw_lang = body.get("lang")
        language = raw_lang[0] if isinstance(raw_lang, list) else raw_lang
        return ParsedDocument(
            title=title,
            author=None,
            language=language if isinstance(language, str) else None,
            format="html",
            page_count=max(1, virtual_page(char_total)),
            blocks=blocks,
            warnings=["HTML saneado: scripts, estilos y contenido activo descartados."],
            parser_version=self.version,
        )


class CSVParser:
    name = "csv"
    version = "stdlib-csv-v1"

    def parse(self, path: Path, *, original_name: str) -> ParsedDocument:
        text = _decode_text(path)
        sample = text[:8192]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            delimiter = dialect.delimiter
        except csv.Error:
            delimiter = ","
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        rows: list[list[str]] = []
        try:
            for row in reader:
                if len(rows) >= MAX_TABLE_ROWS:
                    break
                cleaned = [cell.strip()[:MAX_CELL_CHARS] for cell in row[:MAX_TABLE_COLS]]
                if any(cleaned):
                    rows.append(cleaned)
        except csv.Error as exc:
            raise ParseError(f"CSV inválido: {type(exc).__name__}") from exc
        if not rows:
            raise ParseError("El CSV no contiene filas con datos")
        blocks: list[Block] = []
        header = rows[0]
        chunk_size = 100
        for block_index, start in enumerate(range(1, len(rows), chunk_size)):
            section = [header, *rows[start : start + chunk_size]]
            blocks.append(_table_block(section, order=block_index, page=block_index + 1))
        if not blocks:
            blocks.append(_table_block(rows, order=0, page=1))
        return ParsedDocument(
            title=_title(original_name, "Datos CSV"),
            author=None,
            language=None,
            format="csv",
            page_count=len(blocks),
            blocks=blocks,
            metadata={"delimiter": delimiter, "rows": len(rows)},
            parser_version=self.version,
        )


def _flatten_json(value: Any, prefix: str, out: list[str], depth: int = 0) -> None:
    if len(out) >= 20_000 or depth > MAX_XML_DEPTH:
        return
    if isinstance(value, dict):
        for key, item in value.items():
            _flatten_json(item, f"{prefix}.{key}" if prefix else str(key), out, depth + 1)
    elif isinstance(value, list):
        for index, item in enumerate(value[:5_000]):
            _flatten_json(item, f"{prefix}[{index}]", out, depth + 1)
    else:
        text = "null" if value is None else str(value)
        out.append(f"{prefix or 'valor'}: {text[:MAX_CELL_CHARS]}")


class JSONParser:
    name = "json"
    version = "stdlib-json-v1"

    def parse(self, path: Path, *, original_name: str) -> ParsedDocument:
        text = _decode_text(path)
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ParseError(f"JSON inválido: {exc.msg}") from exc
        lines: list[str] = []
        _flatten_json(data, "", lines)
        if not lines:
            raise ParseError("El JSON no contiene valores extraíbles")
        blocks = _paragraph_blocks(lines, order=0)
        return ParsedDocument(
            title=_title(original_name, "Documento JSON"),
            author=None,
            language=None,
            format="json",
            page_count=max(1, virtual_page(sum(len(line) for line in lines))),
            blocks=blocks,
            metadata={"keys": len(lines)},
            parser_version=self.version,
        )


class XMLParser:
    name = "xml"
    version = "defusedxml-v1"

    def parse(self, path: Path, *, original_name: str) -> ParsedDocument:
        from defusedxml.ElementTree import fromstring

        raw = path.read_bytes()
        if len(raw) > MAX_STRUCTURED_BYTES:
            raise ParseError("El XML excede el límite de 32 MB")
        try:
            root = fromstring(raw)
        except Exception as exc:
            raise ParseError(f"XML inválido o no permitido: {type(exc).__name__}") from exc
        lines: list[str] = []
        stack: list[tuple[ET.Element, int]] = [(root, 0)]
        while stack and len(lines) < 20_000:
            node, depth = stack.pop()
            tag = node.tag.split("}")[-1] if isinstance(node.tag, str) else "nodo"
            text = (node.text or "").strip()
            if text:
                lines.append(f"{tag}: {text[:MAX_CELL_CHARS]}")
            for attribute, value in list(node.attrib.items())[:20]:
                lines.append(f"{tag}@{attribute.split('}')[-1]}: {str(value)[:MAX_CELL_CHARS]}")
            if depth < MAX_XML_DEPTH:
                for child in list(node):
                    stack.append((child, depth + 1))
        if not lines:
            raise ParseError("El XML no contiene texto extraíble")
        blocks = _paragraph_blocks(lines, order=0)
        return ParsedDocument(
            title=_title(original_name, "Documento XML"),
            author=None,
            language=None,
            format="xml",
            page_count=max(1, virtual_page(sum(len(line) for line in lines))),
            blocks=blocks,
            parser_version=self.version,
        )


def _read_member(archive: zipfile.ZipFile, name: str, *, limit: int = 16 * 1024 * 1024) -> bytes:
    info = archive.getinfo(name)
    if info.file_size > limit:
        raise ParseError(f"Miembro OOXML demasiado grande: {name}")
    return archive.read(name)


def _xlsx_rows(archive: zipfile.ZipFile, sheet_path: str, shared: list[str]) -> list[list[str]]:
    from defusedxml.ElementTree import fromstring

    root = fromstring(_read_member(archive, sheet_path))
    rows: list[list[str]] = []
    for row in root.findall(".//main:sheetData/main:row", NS):
        if len(rows) >= MAX_TABLE_ROWS:
            break
        cells: dict[int, str] = {}
        for cell in row.findall("main:c", NS):
            ref = cell.get("r", "A1")
            column_letters = re.match(r"([A-Z]+)", ref)
            index = 0
            if column_letters:
                for letter in column_letters.group(1):
                    index = index * 26 + (ord(letter) - 64)
                index -= 1
            if index >= MAX_TABLE_COLS:
                continue
            kind = cell.get("t")
            value_el = cell.find("main:v", NS)
            inline = cell.find("main:is/main:t", NS)
            if inline is not None:
                raw = inline.text
            elif value_el is not None:
                raw = value_el.text
            else:
                raw = ""
            if raw is None:
                continue
            if kind == "s":
                try:
                    raw = shared[int(raw)]
                except (ValueError, IndexError):
                    raw = ""
            cells[index] = str(raw)[:MAX_CELL_CHARS]
        if cells:
            width = max(cells) + 1
            rows.append([cells.get(i, "") for i in range(width)])
    return rows


class XLSXParser:
    name = "xlsx"
    version = "ooxml-xlsx-v1"

    def parse(self, path: Path, *, original_name: str) -> ParsedDocument:
        from defusedxml.ElementTree import fromstring

        try:
            archive = zipfile.ZipFile(path)
        except zipfile.BadZipFile as exc:
            raise ParseError("XLSX corrupto") from exc
        with archive:
            names = set(archive.namelist())
            if "xl/workbook.xml" not in names:
                raise ParseError("XLSX sin xl/workbook.xml")
            workbook = fromstring(_read_member(archive, "xl/workbook.xml"))
            shared: list[str] = []
            if "xl/sharedStrings.xml" in names:
                shared_root = fromstring(_read_member(archive, "xl/sharedStrings.xml"))
                for item in shared_root.findall("main:si", NS):
                    text = "".join(node.text or "" for node in item.findall(".//main:t", NS))
                    shared.append(text)
            rels: dict[str, str] = {}
            if "xl/_rels/workbook.xml.rels" in names:
                rel_root = fromstring(_read_member(archive, "xl/_rels/workbook.xml.rels"))
                for rel in rel_root.findall("pkg:Relationship", NS):
                    rels[rel.get("Id", "")] = rel.get("Target", "")
            blocks: list[Block] = []
            order = 0
            page = 1
            sheet_titles: list[str] = []
            for sheet in workbook.findall("main:sheets/main:sheet", NS):
                title = sheet.get("name", f"Hoja {page}")
                sheet_titles.append(title)
                rel_id = sheet.get(f"{{{NS['rel']}}}id", "")
                target = rels.get(rel_id, "")
                if target.startswith("/"):
                    sheet_path = target.lstrip("/")
                else:
                    sheet_path = f"xl/{target.lstrip('/')}"
                if sheet_path not in names:
                    page += 1
                    continue
                rows = _xlsx_rows(archive, sheet_path, shared)
                if rows:
                    blocks.append(
                        Block(
                            text=f"### {title}\n\n"
                            + _table_block(rows, order=order, page=page).text,
                            kind="table",
                            order=order,
                            page=page,
                        )
                    )
                    order += 1
                page += 1
            if not blocks:
                raise ParseError("El XLSX no contiene hojas con datos")
            return ParsedDocument(
                title=_title(original_name, "Libro XLSX"),
                author=None,
                language=None,
                format="xlsx",
                page_count=len(sheet_titles),
                blocks=blocks,
                metadata={"sheets": sheet_titles},
                warnings=["Fórmulas y macros no se evalúan; solo se leen valores almacenados."],
                parser_version=self.version,
            )


def _slide_index(name: str) -> int:
    match = re.search(r"(\d+)\.xml$", name)
    return int(match.group(1)) if match else 0


class PPTXParser:
    name = "pptx"
    version = "ooxml-pptx-v1"
    def parse(self, path: Path, *, original_name: str) -> ParsedDocument:
        from defusedxml.ElementTree import fromstring

        try:
            archive = zipfile.ZipFile(path)
        except zipfile.BadZipFile as exc:
            raise ParseError("PPTX corrupto") from exc
        with archive:
            names = [
                name
                for name in archive.namelist()
                if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
            ]
            if not names:
                raise ParseError("El PPTX no contiene diapositivas")
            names.sort(key=_slide_index)
            blocks: list[Block] = []
            for index, name in enumerate(names, start=1):
                root = fromstring(_read_member(archive, name))
                texts = [
                    (node.text or "").strip()
                    for node in root.findall(".//a:t", NS)
                    if (node.text or "").strip()
                ]
                if not texts:
                    continue
                blocks.append(
                    Block(
                        text=f"### Diapositiva {index}\n\n" + "\n".join(texts),
                        kind="paragraph",
                        order=len(blocks),
                        page=index,
                    )
                )
            if not blocks:
                raise ParseError("El PPTX no contiene texto extraíble")
            return ParsedDocument(
                title=_title(original_name, "Presentación PPTX"),
                author=None,
                language=None,
                format="pptx",
                page_count=len(names),
                blocks=blocks,
                warnings=["Se extrae texto de diapositivas; el diseño visual no se interpreta."],
                parser_version=self.version,
            )
