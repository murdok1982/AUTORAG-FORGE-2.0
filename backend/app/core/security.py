"""Seguridad de archivos, sanitización y utilidades de rutas."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from app.core.errors import PayloadTooLargeError, UnsupportedMediaError, ValidationError

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".epub",
    ".docx",
    ".xlsx",
    ".pptx",
    ".txt",
    ".md",
    ".markdown",
    ".html",
    ".htm",
    ".csv",
    ".json",
    ".xml",
}
TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".markdown",
    ".html",
    ".htm",
    ".csv",
    ".json",
    ".xml",
}
MAGIC_PDF = b"%PDF-"
MAGIC_ZIP = b"PK\x03\x04"
TEXT_MIME = {
    "txt": "text/plain; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
    "html": "text/html; charset=utf-8",
    "csv": "text/csv; charset=utf-8",
    "json": "application/json",
    "xml": "application/xml",
}


@dataclass(frozen=True)
class FileInfo:
    format: str
    mime: str
    sha256: str
    size: int
    original_name: str


def sanitize_filename(name: str) -> str:
    """Devuelve un nombre base seguro (sin rutas, control chars ni longitud abusiva)."""
    base = os.path.basename(name.replace("\\", "/"))
    base = unicodedata.normalize("NFKC", base)
    base = "".join(ch for ch in base if ch.isprintable())
    base = re.sub(r"[^\w.\- ()\[\]]+", "_", base, flags=re.UNICODE).strip(" .")
    if not base:
        base = "document"
    return base[:180]


def safe_join(base: Path, *parts: str) -> Path:
    """Une rutas y garantiza que el resultado queda dentro de ``base``."""
    root = base.resolve()
    candidate = root.joinpath(*parts).resolve()
    if candidate != root and not candidate.is_relative_to(root):
        raise ValidationError("Ruta no permitida", details={"path": str(candidate)})
    return candidate


def compute_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def ensure_secure_permissions(path: Path, mode: int = 0o600) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        return


def _validate_zip(path: Path, max_size: int, max_ratio: int) -> list[str]:
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise UnsupportedMediaError("Archivo ZIP/OOXML corrupto") from exc
    with archive:
        infos = archive.infolist()
        if len(infos) > 10000:
            raise ValidationError("El archivo contiene demasiadas entradas")
        total_uncompressed = 0
        for info in infos:
            name = info.filename
            normalized = name.replace("\\", "/")
            if normalized.startswith("/") or ".." in Path(normalized).parts:
                raise ValidationError("Entrada con ruta no segura en el archivo comprimido")
            if info.flag_bits & 0x1:
                raise ValidationError("Archivos cifrados no soportados")
            total_uncompressed += info.file_size
            if info.file_size > 1024 * 1024 and info.compress_size > 0:
                ratio = info.file_size / info.compress_size
                if ratio > max_ratio:
                    raise PayloadTooLargeError("Ratio de compresión anómalo (posible zip bomb)")
        if total_uncompressed > min(max_size * 20, 2 * 1024 * 1024 * 1024):
            raise PayloadTooLargeError("Contenido descomprimido excesivo")
        names = [i.filename for i in infos]
        # XML endurecido: rechazar DOCTYPE con subconjunto interno (XXE/billion laughs).
        for info in infos:
            lower = info.filename.lower()
            if not lower.endswith((".xml", ".opf", ".xhtml", ".rels")):
                continue
            if info.file_size > 4 * 1024 * 1024:
                raise ValidationError("XML interno demasiado grande")
            try:
                sample = archive.read(info)[: 512 * 1024].decode("utf-8", errors="ignore")
            except (OSError, RuntimeError) as exc:
                raise ValidationError("No se pudo leer XML interno") from exc
            compact = re.sub(r"\s+", " ", sample).lower()
            if "<!entity" in compact or re.search(r"<!doctype[^>]*\[", compact):
                raise ValidationError("XML con entidades no permitidas")
        return names


def detect_format(path: Path, original_name: str) -> str:
    """Detecta el formato real mediante magic bytes y estructura, no por extensión."""
    extension = Path(original_name).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise UnsupportedMediaError(f"Extensión no soportada: {extension or 'sin extensión'}")
    with path.open("rb") as handle:
        head = handle.read(8)
    if head.startswith(MAGIC_PDF):
        if extension != ".pdf":
            raise UnsupportedMediaError("El contenido es PDF pero la extensión no coincide")
        return "pdf"
    if head.startswith(MAGIC_ZIP):
        if extension not in {".epub", ".docx", ".xlsx", ".pptx"}:
            raise UnsupportedMediaError("Contenedor ZIP con extensión no permitida")
        return _detect_zip_format(path, extension)
    # Texto: validar decodificación y ausencia de bytes binarios de control.
    sample = path.read_bytes()[:65536]
    if b"\x00" in sample:
        raise UnsupportedMediaError("El archivo contiene datos binarios no soportados")
    try:
        decoded = sample.decode("utf-8")
    except UnicodeDecodeError:
        try:
            decoded = sample.decode("cp1252")
        except UnicodeDecodeError as exc:
            raise UnsupportedMediaError("Codificación de texto no reconocida") from exc
    if extension == ".pdf":
        raise UnsupportedMediaError("Extensión PDF pero contenido no es PDF")
    if extension in {".epub", ".docx", ".xlsx", ".pptx"}:
        raise UnsupportedMediaError("Extensión OOXML/EPUB pero contenido no es un ZIP válido")
    if extension in {".md", ".markdown"}:
        return "md"
    if extension == ".txt":
        return "txt"
    if extension in {".html", ".htm"}:
        return "html"
    if extension == ".csv":
        return "csv"
    if extension == ".json":
        try:
            json.loads(decoded)
        except (json.JSONDecodeError, ValueError) as exc:
            raise UnsupportedMediaError("Extensión JSON pero contenido no es JSON válido") from exc
        return "json"
    if extension == ".xml":
        try:
            from defusedxml.ElementTree import fromstring

            fromstring(sample)
        except Exception as exc:
            raise UnsupportedMediaError("Extensión XML pero contenido no es XML válido") from exc
        return "xml"
    raise UnsupportedMediaError(f"Extensión no soportada: {extension}")


def _detect_zip_format(path: Path, extension: str) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            if "mimetype" in names:
                mime = archive.read("mimetype").decode("ascii", errors="ignore").strip()
                if mime == "application/epub+zip":
                    if extension != ".epub":
                        raise UnsupportedMediaError(
                            "El contenido es EPUB pero la extensión no coincide"
                        )
                    return "epub"
            if "word/document.xml" in names:
                if extension != ".docx":
                    raise UnsupportedMediaError(
                        "El contenido es DOCX pero la extensión no coincide"
                    )
                return "docx"
            if "xl/workbook.xml" in names:
                if extension != ".xlsx":
                    raise UnsupportedMediaError(
                        "El contenido es XLSX pero la extensión no coincide"
                    )
                return "xlsx"
            if "ppt/presentation.xml" in names:
                if extension != ".pptx":
                    raise UnsupportedMediaError(
                        "El contenido es PPTX pero la extensión no coincide"
                    )
                return "pptx"
    except zipfile.BadZipFile as exc:
        raise UnsupportedMediaError("Contenedor ZIP corrupto") from exc
    raise UnsupportedMediaError("Contenedor ZIP no reconocido (EPUB, DOCX, XLSX o PPTX)")


def validate_upload(
    source: Path,
    original_name: str,
    *,
    max_size: int,
    max_ratio: int,
) -> FileInfo:
    size = source.stat().st_size
    if source.is_symlink():
        raise ValidationError("No se aceptan enlaces simbólicos como documentos")
    if size == 0:
        raise ValidationError("El archivo está vacío")
    if size > max_size:
        raise PayloadTooLargeError(
            f"El archivo supera el límite de {max_size // (1024 * 1024)} MB"
        )
    fmt = detect_format(source, original_name)
    if fmt in {"epub", "docx", "xlsx", "pptx"}:
        _validate_zip(source, max_size, max_ratio)
    digest = compute_sha256(source)
    mime = {
        "pdf": "application/pdf",
        "epub": "application/epub+zip",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    }.get(fmt)
    if mime is None:
        mime = TEXT_MIME[fmt]
    return FileInfo(fmt, mime, digest, size, sanitize_filename(original_name))


def save_stream(
    stream: BinaryIO, destination: Path, *, max_size: int, chunk_size: int = 1024 * 1024
) -> int:
    """Escribe un stream en disco aplicando límite estricto de tamaño."""
    total = 0
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as handle:
        while True:
            block = stream.read(chunk_size)
            if not block:
                break
            total += len(block)
            if total > max_size:
                handle.close()
                destination.unlink(missing_ok=True)
                raise PayloadTooLargeError(
                    f"El archivo supera el límite de {max_size // (1024 * 1024)} MB"
                )
            handle.write(block)
    ensure_secure_permissions(destination)
    return total


def store_immutable_copy(source: Path, library_dir: Path, sha256: str, fmt: str) -> Path:
    library_dir.mkdir(parents=True, exist_ok=True)
    target = safe_join(library_dir, f"{sha256}.{fmt}")
    if not target.exists():
        fd, tmp_name = tempfile.mkstemp(dir=str(library_dir), prefix=".tmp-")
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            shutil.copyfile(source, tmp_path)
            ensure_secure_permissions(tmp_path, 0o400)
            os.replace(tmp_path, target)
        finally:
            tmp_path.unlink(missing_ok=True)
    return target


def extract_text_from_binary(data: bytes) -> str:
    for encoding in ("utf-8", "utf-16", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return ""
