"""Servicio de ingesta: validación, deduplicación, copia inmutable y encolado."""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import sqlite3
import tempfile
import uuid
from pathlib import Path
from typing import Any, BinaryIO

from app.config import Settings
from app.core.container import ServiceContainer
from app.core.errors import NotFoundError, ValidationError
from app.core.security import (
    FileInfo,
    compute_sha256,
    safe_join,
    sanitize_filename,
    save_stream,
    validate_upload,
)
from app.core.utils import utcnow
from app.db.connection import Database
from app.db.repositories.documents import DocumentRepository
from app.db.repositories.jobs import JobRepository
from app.ingestion.parsers.registry import supported_formats

logger = logging.getLogger(__name__)


class IngestionService:
    def __init__(self, container: ServiceContainer) -> None:
        self.container = container
        self.settings: Settings = container.settings
        self.db: Database = container.db
        self.documents: DocumentRepository = container.documents
        self.jobs: JobRepository = container.jobs

    async def ingest_upload(
        self,
        stream: BinaryIO,
        filename: str,
        *,
        category: str | None = None,
    ) -> dict[str, Any]:
        safe_name = sanitize_filename(filename)
        if Path(safe_name).suffix.lower().lstrip(".") not in (
            set(supported_formats()) | {"markdown"}
        ):
            raise ValidationError(
                "Formato no soportado",
                details={"supported": sorted(supported_formats())},
            )
        temp_dir = self.settings.tmp_path
        temp_dir.mkdir(parents=True, exist_ok=True)
        temp_path = temp_dir / f"upload-{uuid.uuid4().hex}"
        try:
            save_stream(stream, temp_path, max_size=self.settings.max_file_size_bytes)
            return await self._ingest_file(temp_path, safe_name, category=category)
        finally:
            temp_path.unlink(missing_ok=True)

    async def ingest_path(self, path: Path, *, category: str | None = None) -> dict[str, Any]:
        if not await asyncio.to_thread(path.is_file):
            raise NotFoundError("Archivo no encontrado en inbox")
        safe_name = sanitize_filename(path.name)
        return await self._ingest_file(path, safe_name, category=category)

    async def _ingest_file(
        self, source: Path, safe_name: str, *, category: str | None
    ) -> dict[str, Any]:
        info: FileInfo = validate_upload(
            source,
            safe_name,
            max_size=self.settings.max_file_size_bytes,
            max_ratio=self.settings.max_decompression_ratio,
        )
        existing = self.documents.get_by_sha(info.sha256)
        if existing:
            return {"document": existing, "job": None, "duplicate": True}
        library_path = self._store_library_copy(source, info)
        try:
            doc = self.documents.create(
                sha256=info.sha256,
                title=Path(safe_name).stem.replace("_", " ").replace("-", " ").strip()
                or safe_name,
                fmt=info.format,
                file_path=library_path.relative_to(self.settings.storage_path).as_posix(),
                file_size=info.size,
                category=category,
                metadata={
                    "original_name": safe_name,
                    "mime": info.mime,
                    "uploaded_at": utcnow(),
                },
            )
        except sqlite3.IntegrityError:
            existing_doc = self.documents.get_by_sha(info.sha256)
            if existing_doc is None:
                raise
            return {"document": existing_doc, "job": None, "duplicate": True}
        job = self.jobs.create(
            job_type="ingest",
            doc_id=doc["id"],
            payload={"doc_id": doc["id"], "format": info.format},
            priority=100,
            max_attempts=self.settings.job_retry_limit,
        )
        self.container.audit.log(
            "document_ingested",
            target=doc["id"],
            details={"sha256": info.sha256, "format": info.format, "job": job["id"]},
        )
        self.jobs.add_event(
            job_id=job["id"],
            doc_id=doc["id"],
            stage="VALIDATE",
            message="Documento validado y encolado",
            data={"format": info.format, "size": info.size, "sha256": info.sha256},
        )
        await self.container.events.publish(
            "ingestion",
            {"kind": "queued", "doc_id": doc["id"], "job_id": job["id"]},
        )
        return {"document": doc, "job": job, "duplicate": False}

    def _store_library_copy(self, source: Path, info: FileInfo) -> Path:
        prefix = info.sha256[:2]
        directory = safe_join(self.settings.library_path, prefix)
        directory.mkdir(parents=True, exist_ok=True)
        target = safe_join(directory, f"{info.sha256}.{info.format}")
        if not target.exists():
            fd, tmp_name = tempfile.mkstemp(dir=str(directory), prefix=".inmutable-")
            os.close(fd)
            tmp_path = Path(tmp_name)
            try:
                shutil.copyfile(source, tmp_path)
                os.chmod(tmp_path, 0o400)
                os.replace(tmp_path, target)
            finally:
                tmp_path.unlink(missing_ok=True)
        return target

    async def scan_inbox(self) -> dict[str, Any]:
        if not self.settings.inbox_path.exists():
            return {"found": 0, "queued": 0, "duplicates": 0, "errors": []}
        queued = 0
        duplicates = 0
        errors: list[dict[str, str]] = []
        found = 0
        for path in sorted(self.settings.inbox_path.iterdir()):
            if not path.is_file() or path.name.startswith("."):
                continue
            if path.suffix.lower() not in {f".{fmt}" for fmt in supported_formats()}:
                continue
            found += 1
            try:
                result = await self.ingest_path(path)
                if result["duplicate"]:
                    duplicates += 1
                else:
                    queued += 1
            except Exception as exc:
                errors.append(
                    {"file": sanitize_filename(path.name), "error": f"{type(exc).__name__}"}
                )
        return {"found": found, "queued": queued, "duplicates": duplicates, "errors": errors}

    async def reprocess(self, doc_id: str) -> dict[str, Any]:
        doc = self.documents.get(doc_id)
        job = self.jobs.create(
            job_type="reprocess",
            doc_id=doc_id,
            payload={"doc_id": doc_id, "format": doc["format"]},
            priority=110,
            max_attempts=self.settings.job_retry_limit,
        )
        self.documents.update(doc_id, status="QUEUED", error=None)
        self.container.audit.log("document_reprocess", target=doc_id, details={"job": job["id"]})
        return {"document": self.documents.get(doc_id), "job": job}

    async def cancel(self, doc_id: str) -> dict[str, Any]:
        doc = self.documents.get(doc_id)
        rows = self.container.db.query_all(
            "SELECT * FROM jobs WHERE doc_id=? AND status IN ('queued','running') "
            "ORDER BY created_at DESC LIMIT 1",
            (doc_id,),
        )
        if not rows:
            return {"document": doc, "cancelled": False, "reason": "sin_jobs_activos"}
        job = self.jobs.request_cancel(rows[0]["id"])
        self.documents.update(doc_id, status="CANCELLED")
        return {"document": self.documents.get(doc_id), "job": job, "cancelled": True}

    def document_file(self, doc: dict[str, Any]) -> Path:
        path = safe_join(self.settings.storage_path, doc["file_path"])
        if not path.is_file():
            raise NotFoundError("Archivo original no encontrado")
        if compute_sha256(path) != doc["sha256"]:
            raise NotFoundError("El archivo original no coincide con su hash")
        return path
