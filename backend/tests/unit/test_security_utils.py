from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path

import pytest

from app.core.errors import PayloadTooLargeError, UnsupportedMediaError, ValidationError
from app.core.security import (
    compute_sha256,
    detect_format,
    ensure_secure_permissions,
    safe_join,
    sanitize_filename,
    save_stream,
    sha256_bytes,
    store_immutable_copy,
    validate_upload,
)


def test_sanitize_filename_removes_paths_and_controls() -> None:
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("a\\b\\c.txt") == "c.txt"
    assert sanitize_filename("doc\x00umento.txt") == "documento.txt"
    assert sanitize_filename("   ...   ") == "document"
    assert len(sanitize_filename("a" * 500 + ".txt")) <= 180


def test_safe_join_rejects_symlink_escape(tmp_path: Path) -> None:
    base = tmp_path / "base"
    outside = tmp_path / "outside"
    base.mkdir()
    outside.mkdir()
    (base / "link").symlink_to(outside)
    with pytest.raises(ValidationError):
        safe_join(base, "link", "secret.txt")


def test_save_stream_enforces_limit_and_cleans_partial_file(tmp_path: Path) -> None:
    destination = tmp_path / "out.bin"
    with pytest.raises(PayloadTooLargeError):
        save_stream(io.BytesIO(b"x" * 100), destination, max_size=10, chunk_size=8)
    assert not destination.exists()


def test_save_stream_writes_and_hashes(tmp_path: Path) -> None:
    destination = tmp_path / "ok.txt"
    size = save_stream(io.BytesIO(b"contenido"), destination, max_size=100)
    assert size == 9
    assert compute_sha256(destination) == sha256_bytes(b"contenido")


def test_ensure_secure_permissions_is_best_effort(tmp_path: Path) -> None:
    path = tmp_path / "file.txt"
    path.write_text("x", encoding="utf-8")
    ensure_secure_permissions(path, 0o600)
    assert os.stat(path).st_mode & 0o777 == 0o600


def test_detect_format_rejects_extension_content_mismatch(tmp_path: Path) -> None:
    pdf_as_txt = tmp_path / "x.txt"
    pdf_as_txt.write_bytes(b"%PDF-1.7\n")
    with pytest.raises(UnsupportedMediaError):
        detect_format(pdf_as_txt, "x.txt")
    pdf_extension_text = tmp_path / "x.pdf"
    pdf_extension_text.write_text("solo texto", encoding="utf-8")
    with pytest.raises(UnsupportedMediaError):
        detect_format(pdf_extension_text, "x.pdf")
    zip_named_txt = tmp_path / "x.txt"
    zip_named_txt.write_bytes(b"PK\x03\x04")
    with pytest.raises((UnsupportedMediaError, zipfile.BadZipFile)):
        detect_format(zip_named_txt, "x.txt")


def test_detect_format_rejects_binary_and_unknown_encoding(tmp_path: Path) -> None:
    binary = tmp_path / "x.txt"
    binary.write_bytes(b"texto\x00con nul")
    with pytest.raises(UnsupportedMediaError):
        detect_format(binary, "x.txt")
    latin = tmp_path / "latin.txt"
    latin.write_bytes("café".encode("latin-1") + b"\xff\xfe\x81")
    with pytest.raises(UnsupportedMediaError):
        detect_format(latin, "latin.txt")


def _zip(path: Path, entries: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return path


def test_zip_traversal_absolute_and_too_many_entries(tmp_path: Path) -> None:
    traversal = _zip(
        tmp_path / "evil.docx",
        {"word/document.xml": b"<x/>", "../escape.xml": b"<x/>"},
    )
    with pytest.raises(ValidationError, match="ruta no segura"):
        validate_upload(traversal, "evil.docx", max_size=10_000_000, max_ratio=100)
    absolute = _zip(
        tmp_path / "abs.docx",
        {"word/document.xml": b"<x/>", "/etc/passwd": b"x"},
    )
    with pytest.raises(ValidationError, match="ruta no segura"):
        validate_upload(absolute, "abs.docx", max_size=10_000_000, max_ratio=100)
    many = _zip(
        tmp_path / "many.docx",
        {"word/document.xml": b"<x/>", **{f"f{i}.xml": b"<x/>" for i in range(10001)}},
    )
    with pytest.raises(ValidationError, match="demasiadas entradas"):
        validate_upload(many, "many.docx", max_size=10_000_000, max_ratio=100)


def test_zip_rejects_encrypted_entries(tmp_path: Path) -> None:
    path = _zip(tmp_path / "enc.docx", {"word/document.xml": b"<x/>"})
    # Marca manualmente el flag de cifrado en el directorio central.
    raw = bytearray(path.read_bytes())
    index = raw.find(b"PK\x01\x02")
    raw[index + 8] |= 0x1
    path.write_bytes(bytes(raw))
    with pytest.raises(ValidationError, match="cifrados"):
        validate_upload(path, "enc.docx", max_size=10_000_000, max_ratio=100)


def test_zip_rejects_xxe_and_oversized_xml(tmp_path: Path) -> None:
    xxe = _zip(
        tmp_path / "xxe.docx",
        {"word/document.xml": b'<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><x/>'},
    )
    with pytest.raises(ValidationError, match="entidades"):
        validate_upload(xxe, "xxe.docx", max_size=10_000_000, max_ratio=100)
    huge = _zip(
        tmp_path / "huge.docx",
        {"word/document.xml": b"<x>" + b"a" * (5 * 1024 * 1024) + b"</x>"},
    )
    with pytest.raises(ValidationError, match="XML interno demasiado grande"):
        validate_upload(huge, "huge.docx", max_size=10_000_000, max_ratio=1_000_000)


def test_store_immutable_copy_is_deduplicated(tmp_path: Path) -> None:
    source = tmp_path / "src.txt"
    source.write_text("contenido", encoding="utf-8")
    first = store_immutable_copy(source, tmp_path / "lib", "a" * 64, "txt")
    mtime = first.stat().st_mtime_ns
    second = store_immutable_copy(source, tmp_path / "lib", "a" * 64, "txt")
    assert first == second
    assert second.stat().st_mtime_ns == mtime
    assert second.is_relative_to(tmp_path / "lib")
