from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from app.contracts import ParsedAsset
from app.core.errors import NotFoundError, ValidationError
from app.ingestion.assets import AssetService


def _asset(data: bytes = b"fake-png-bytes", ext: str = "png") -> ParsedAsset:
    return ParsedAsset(
        sha256=hashlib.sha256(data).hexdigest(),
        data=data,
        ext=ext,
        page=2,
        kind="figure",
        width=100,
        height=80,
    )


def test_store_deduplicates_and_writes_file(container) -> None:
    service = AssetService(container.settings, container.db, container.llm)
    container.documents.create(
        sha256="sha_doc",
        title="Doc",
        fmt="pdf",
        file_path="library/sha_doc.pdf",
        file_size=10,
    )
    doc_id = container.documents.list_documents()[0][0]["id"]
    asset = _asset()
    first = service.store(doc_id, asset)
    second = service.store(doc_id, asset)
    assert first["id"] == second["id"]
    rows = service.list_for_doc(doc_id)
    assert len(rows) == 1
    path = service.resolve(doc_id, asset.sha256)
    assert path.read_bytes() == b"fake-png-bytes"
    assert path.is_relative_to(container.settings.assets_path)


def test_resolve_detects_tampered_file(container) -> None:
    service = AssetService(container.settings, container.db, container.llm)
    container.documents.create(
        sha256="sha_doc2",
        title="Doc2",
        fmt="pdf",
        file_path="library/sha_doc2.pdf",
        file_size=10,
    )
    doc_id = container.documents.list_documents()[0][0]["id"]
    asset = _asset(b"original")
    service.store(doc_id, asset)
    path = service.resolve(doc_id, asset.sha256)
    path.write_bytes(b"manipulado")
    with pytest.raises(NotFoundError):
        service.resolve(doc_id, asset.sha256)


def test_unknown_asset_not_found(container) -> None:
    service = AssetService(container.settings, container.db, container.llm)
    with pytest.raises(NotFoundError):
        service.resolve("doc_x", "0" * 64)


def test_resolve_rejects_escape(tmp_path: Path, container) -> None:
    service = AssetService(container.settings, container.db, container.llm)
    container.documents.create(
        sha256="sha_doc3",
        title="Doc3",
        fmt="pdf",
        file_path="library/sha_doc3.pdf",
        file_size=10,
    )
    doc_id = container.documents.list_documents()[0][0]["id"]
    with container.db.transaction() as conn:
        conn.execute(
            "INSERT INTO document_assets(id, doc_id, sha256, path, kind, created_at) "
            "VALUES ('ast_x',?,'abc','../escape.png','figure','now')",
            (doc_id,),
        )
    with pytest.raises(ValidationError):
        service.resolve(doc_id, "abc")
