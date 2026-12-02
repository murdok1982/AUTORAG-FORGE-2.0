"""Ingesta end-to-end de los formatos estructurados nuevos."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import upload_fixture, wait_for_status


def _xlsx_file(path: Path) -> None:
    workbook = (
        '<?xml version="1.0"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Ventas" sheetId="1" r:id="rId1"/></sheets></workbook>'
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
        '<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Producto</t></is></c>'
        '<c r="B1" t="inlineStr"><is><t>Ingresos</t></is></c></row>'
        '<row r="2"><c r="A2" t="inlineStr"><is><t>Forge</t></is></c>'
        '<c r="B2"><v>1250</v></c></row></sheetData></worksheet>'
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", rels)
        archive.writestr("xl/worksheets/sheet1.xml", sheet)


def _ingest(client: TestClient, path: Path, expected_format: str) -> dict:
    upload = upload_fixture(client, path)
    assert upload.status_code in (200, 201), upload.text
    document = upload.json()["document"]
    assert document["format"] == expected_format
    ready = wait_for_status(client, document["id"], timeout=120)
    assert ready["status"] == "READY"
    return ready


def test_html_ingestion_pipeline(worker_client: TestClient, tmp_path: Path) -> None:
    path = tmp_path / "manual.html"
    path.write_text(
        "<html lang='es'><head><title>Manual técnico</title></head><body>"
        "<h1>Recuperación híbrida</h1>"
        "<p>La recuperación híbrida combina BM25 con vectores densos y fusión RRF.</p>"
        "<script>alert('xss')</script></body></html>",
        encoding="utf-8",
    )
    document = _ingest(worker_client, path, "html")
    assert document["page_count"] >= 1
    detail = worker_client.get(f"/api/v1/documents/{document['id']}").json()
    assert detail["counts"]["chunks"] >= 1


def test_csv_ingestion_pipeline(worker_client: TestClient, tmp_path: Path) -> None:
    path = tmp_path / "ventas.csv"
    path.write_text("producto;importe\nForge;1250\nOtro;300\n", encoding="utf-8")
    document = _ingest(worker_client, path, "csv")
    assert document["page_count"] >= 1


def test_xlsx_ingestion_pipeline(worker_client: TestClient, tmp_path: Path) -> None:
    path = tmp_path / "ventas.xlsx"
    _xlsx_file(path)
    document = _ingest(worker_client, path, "xlsx")
    assert document["page_count"] == 1


def test_json_ingestion_pipeline(worker_client: TestClient, tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"sistema": "Forge", "version": "3.0"}), encoding="utf-8")
    document = _ingest(worker_client, path, "json")
    assert document["page_count"] >= 1


def test_formats_endpoint_lists_structured_formats(worker_client: TestClient) -> None:
    body = worker_client.get("/api/v1/ingestion/formats").json()
    formats = {item["format"] for item in body["supported"]}
    assert {"html", "csv", "json", "xml", "xlsx", "pptx"} <= formats
