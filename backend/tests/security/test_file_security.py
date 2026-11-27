from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.errors import PayloadTooLargeError, UnsupportedMediaError, ValidationError
from app.core.security import (
    detect_format,
    safe_join,
    sanitize_filename,
    validate_upload,
)
from app.main import create_app
from tests.conftest import make_settings, upload_fixture


def test_path_traversal_filename_sanitized() -> None:
    sanitized = sanitize_filename("../../etc/passwd.pdf")
    assert "/" not in sanitized
    assert ".." not in sanitized
    assert sanitized.endswith(".pdf")


def test_safe_join_rejects_escape(tmp_path: Path) -> None:
    base = tmp_path / "storage"
    base.mkdir()
    with pytest.raises(ValidationError):
        safe_join(base, "..", "secret.txt")
    assert safe_join(base, "ok.txt") == (base / "ok.txt").resolve()


def test_validate_upload_magic_mismatch(tmp_path: Path, fixtures: dict[str, Path]) -> None:
    fake = tmp_path / "fake.pdf"
    fake.write_bytes(b"this is plain text, not a pdf")
    with pytest.raises(UnsupportedMediaError):
        validate_upload(fake, "fake.pdf", max_size=10_000_000, max_ratio=100)


def test_validate_upload_rejects_wrong_extension(tmp_path: Path) -> None:
    binary = tmp_path / "file.bin"
    binary.write_bytes(b"\x00\x01\x02")
    with pytest.raises(UnsupportedMediaError):
        detect_format(binary, "file.bin")


def test_zip_bomb_rejected(fixtures: dict[str, Path]) -> None:
    with pytest.raises(PayloadTooLargeError):
        validate_upload(
            fixtures["zipbomb"], "zipbomb.epub", max_size=5_000_000, max_ratio=100
        )


def test_epub_path_traversal_rejected(fixtures: dict[str, Path]) -> None:
    with pytest.raises(ValidationError):
        validate_upload(
            fixtures["evil_epub"], "evil.epub", max_size=5_000_000, max_ratio=100
        )


def test_docx_xml_entity_rejected(fixtures: dict[str, Path]) -> None:
    with pytest.raises(ValidationError):
        validate_upload(
            fixtures["evil_docx"], "evil.docx", max_size=5_000_000, max_ratio=100
        )


def test_upload_with_traversal_name_stays_inside_storage(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    response = upload_fixture(worker_client, fixtures["txt"], filename="../../escape.txt")
    assert response.status_code == 201
    doc_id = response.json()["document"]["id"]
    container = worker_client.app.state.container
    doc = container.documents.get(doc_id)
    path = (container.settings.storage_path / doc["file_path"]).resolve()
    assert path.is_relative_to(container.settings.storage_path.resolve())
    assert "original_name" in doc["metadata"]
    assert "escape.txt" in doc["metadata"]["original_name"]


def test_upload_too_large(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, MAX_FILE_SIZE_MB=1, WORKER_ENABLED=False)
    app = create_app(settings)
    big = tmp_path / "big.txt"
    big.write_bytes(b"a" * (1_200_000))
    with TestClient(app) as client:
        response = upload_fixture(client, big)
        assert response.status_code == 413
        assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_unsupported_media(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, WORKER_ENABLED=False)
    app = create_app(settings)
    payload = tmp_path / "script.exe"
    payload.write_bytes(b"MZ\x90\x00binary")
    with TestClient(app) as client:
        response = upload_fixture(client, payload)
        assert response.status_code in {415, 422}
        assert response.json()["error"]["code"] in {"UNSUPPORTED_MEDIA", "VALIDATION_ERROR"}


def test_symlink_document_is_rejected(tmp_path: Path) -> None:
    from app.core.errors import ValidationError
    from app.core.security import validate_upload

    target = tmp_path / "real.txt"
    target.write_text("contenido real", encoding="utf-8")
    link = tmp_path / "link.txt"
    link.symlink_to(target)
    with pytest.raises(ValidationError, match="simbólicos"):
        validate_upload(
            link, "link.txt", max_size=1024 * 1024, max_ratio=100
        )
