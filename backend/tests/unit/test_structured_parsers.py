from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from app.core.errors import UnsupportedMediaError
from app.core.security import detect_format, validate_upload
from app.ingestion.parsers.base import ParseError
from app.ingestion.parsers.registry import get_parser, parser_manifest, supported_formats


def _write(tmp_path: Path, name: str, data: bytes) -> Path:
    path = tmp_path / name
    path.write_bytes(data)
    return path


def _xlsx(path: Path, value: str = "Hola XLSX") -> Path:
    workbook = (
        '<?xml version="1.0"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Datos" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    rels = (
        '<?xml version="1.0"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="worksheet" Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    sheet = (
        '<?xml version="1.0"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<sheetData><row r=\"1\">"
        '<c r="A1" t="inlineStr"><is><t>Columna</t></is></c>'
        f'<c r="B1" t="inlineStr"><is><t>{value}</t></is></c>'
        "</row></sheetData></worksheet>"
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", rels)
        archive.writestr("xl/worksheets/sheet1.xml", sheet)
    return path


def _pptx(path: Path, title: str = "Diapositiva inicial") -> Path:
    presentation = (
        '<?xml version="1.0"?>'
        '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"/>'
    )
    slide = (
        '<?xml version="1.0"?>'
        '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        "<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r>"
        f"<a:t>{title}</a:t>"
        "</a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>"
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("ppt/presentation.xml", presentation)
        archive.writestr("ppt/slides/slide1.xml", slide)
    return path


def test_registry_lists_all_formats() -> None:
    formats = supported_formats()
    for fmt in ("pdf", "epub", "docx", "txt", "md", "html", "csv", "json", "xml", "xlsx", "pptx"):
        assert fmt in formats
    manifest = {item["format"]: item for item in parser_manifest()}
    assert manifest["xlsx"]["version"] == "ooxml-xlsx-v1"
    assert manifest["pptx"]["version"] == "ooxml-pptx-v1"


def test_html_parser_sanitizes_and_preserves_structure(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "manual.html",
        (
            "<html lang='es'><head><title>Manual</title><style>x{}</style></head><body>"
            "<script>alert(1)</script><h1>Capítulo</h1><p>Texto <b>seguro</b>.</p>"
            "<table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table>"
            "</body></html>"
        ).encode(),
    )
    assert detect_format(path, "manual.html") == "html"
    document = get_parser("html").parse(path, original_name="manual.html")
    assert document.title == "Manual"
    assert document.format == "html"
    text = "\n".join(block.text for block in document.blocks)
    assert "Capítulo" in text and "Texto seguro" in text
    assert "alert(1)" not in text
    assert any(block.kind == "table" for block in document.blocks)


def test_csv_parser_builds_tables(tmp_path: Path) -> None:
    path = _write(tmp_path, "datos.csv", b"nombre;valor\nalfa;1\nbeta;2\n")
    assert detect_format(path, "datos.csv") == "csv"
    document = get_parser("csv").parse(path, original_name="datos.csv")
    assert document.metadata["delimiter"] == ";"
    assert document.metadata["rows"] == 3
    assert any(block.kind == "table" and "alfa" in block.text for block in document.blocks)


def test_json_parser_flattens_values(tmp_path: Path) -> None:
    path = _write(
        tmp_path, "config.json", json.dumps({"nombre": "Forge", "items": [1, 2]}).encode()
    )
    assert detect_format(path, "config.json") == "json"
    document = get_parser("json").parse(path, original_name="config.json")
    text = "\n".join(block.text for block in document.blocks)
    assert "nombre: Forge" in text
    assert "items[0]: 1" in text


def test_xml_parser_reads_text_and_rejects_entities(tmp_path: Path) -> None:
    good = _write(tmp_path, "datos.xml", b"<root><nombre>Forge</nombre></root>")
    assert detect_format(good, "datos.xml") == "xml"
    document = get_parser("xml").parse(good, original_name="datos.xml")
    assert "Forge" in "\n".join(block.text for block in document.blocks)

    evil = _write(
        tmp_path,
        "evil.xml",
        (
            b'<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
            b"<root>&xxe;</root>"
        ),
    )
    with pytest.raises(UnsupportedMediaError):
        detect_format(evil, "evil.xml")


def test_xlsx_parser_reads_sheets(tmp_path: Path) -> None:
    path = _xlsx(tmp_path / "libro.xlsx")
    assert detect_format(path, "libro.xlsx") == "xlsx"
    document = get_parser("xlsx").parse(path, original_name="libro.xlsx")
    assert document.metadata["sheets"] == ["Datos"]
    assert document.page_count == 1
    text = "\n".join(block.text for block in document.blocks)
    assert "Columna" in text and "Hola XLSX" in text


def test_pptx_parser_reads_slides(tmp_path: Path) -> None:
    path = _pptx(tmp_path / "charla.pptx")
    assert detect_format(path, "charla.pptx") == "pptx"
    document = get_parser("pptx").parse(path, original_name="charla.pptx")
    assert document.page_count == 1
    text = "\n".join(block.text for block in document.blocks)
    assert "Diapositiva inicial" in text


def test_zip_extension_mismatch_is_rejected(tmp_path: Path) -> None:
    path = _xlsx(tmp_path / "libro.xlsx")
    renamed = tmp_path / "libro.docx"
    renamed.write_bytes(path.read_bytes())
    with pytest.raises(UnsupportedMediaError):
        detect_format(renamed, "libro.docx")


def test_declared_extension_must_match_content(tmp_path: Path) -> None:
    fake = _write(tmp_path, "datos.json", b"esto no es json")
    with pytest.raises(UnsupportedMediaError):
        detect_format(fake, "datos.json")
    with pytest.raises(UnsupportedMediaError):
        detect_format(fake, "datos.xlsx")


def test_validate_upload_accepts_structured_zip(tmp_path: Path) -> None:
    path = _pptx(tmp_path / "charla.pptx")
    info = validate_upload(path, "charla.pptx", max_size=10 * 1024 * 1024, max_ratio=100)
    assert info.format == "pptx"
    assert info.mime.endswith("presentationml.presentation")


def test_parser_rejects_empty_structured_content(tmp_path: Path) -> None:
    empty_json = _write(tmp_path, "vacio.json", b"{}")
    with pytest.raises(ParseError):
        get_parser("json").parse(empty_json, original_name="vacio.json")
