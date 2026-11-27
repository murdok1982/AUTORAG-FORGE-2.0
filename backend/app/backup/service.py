"""Backup consistente y restauración aislada verificada."""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import sqlite3
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.container import ServiceContainer
from app.core.errors import NotFoundError, ValidationError
from app.core.security import safe_join, sha256_bytes
from app.core.utils import utcnow

logger = logging.getLogger(__name__)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


class BackupService:
    def __init__(self, container: ServiceContainer) -> None:
        self.container = container
        self.settings = container.settings

    async def _pause_worker(self) -> None:
        worker = self.container.worker
        if worker is None or not worker.running:
            return
        worker.paused = True
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            running = int(
                self.container.db.scalar(
                    "SELECT COUNT(*) FROM jobs WHERE status='running'"
                )
                or 0
            )
            if running == 0:
                return
            import asyncio

            await asyncio.sleep(0.2)
        raise ValidationError("No se pudo pausar la cola para el backup")

    def _resume_worker(self) -> None:
        worker = self.container.worker
        if worker is not None:
            worker.paused = False

    async def create_backup(self) -> dict[str, Any]:
        await self._pause_worker()
        try:
            name = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            destination = safe_join(self.settings.backups_path, name)
            suffix = 1
            while destination.exists():
                destination = safe_join(self.settings.backups_path, f"{name}-{suffix}")
                suffix += 1
            destination.mkdir(parents=True, exist_ok=False)
            db_backup = destination / "app.db"
            self.container.db.backup_to(db_backup)
            integrity = "unknown"
            with sqlite3.connect(str(db_backup)) as conn:
                row = conn.execute("PRAGMA integrity_check").fetchone()
                integrity = str(row[0]) if row else "unknown"
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                conn.execute("PRAGMA journal_mode=DELETE")
            if integrity != "ok":
                raise ValidationError(
                    "El backup de SQLite no supera integrity_check",
                    details={"integrity": integrity},
                )
            for source_name, target_name in (
                ("library_path", "library"),
                ("assets_path", "assets"),
            ):
                source = getattr(self.settings, source_name)
                if source.exists():
                    shutil.copytree(source, destination / target_name)
            qdrant_file = destination / "qdrant" / "chunks.jsonl"
            qdrant_ok = self.container.vector.snapshot_to(
                self.container.collection, qdrant_file
            )
            config = {
                "embedding_version": self.container.embeddings.version,
                "embedding_dim": self.container.embeddings.dim,
                "collection": self.container.collection,
                "runtime_settings": self.container.settings_repo.all(),
            }
            (destination / "config.json").write_text(
                json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            files: list[dict[str, Any]] = []
            for path in sorted(destination.rglob("*")):
                if (
                    path.is_file()
                    and path.name != "manifest.json"
                    and not path.name.endswith(("-wal", "-shm"))
                ):
                    files.append(
                        {
                            "path": path.relative_to(destination).as_posix(),
                            "size": path.stat().st_size,
                            "sha256": _sha256_file(path),
                        }
                    )
            counts = {
                "documents": self.container.documents.stats()["total"],
                "chunks": self.container.chunks.count(),
                "entities": self.container.graph.stats()["entities"],
                "relations": self.container.graph.stats()["relations"],
            }
            manifest = {
                "backup_id": destination.name,
                "created_at": utcnow(),
                "app_version": "2.0.0",
                "sqlite_integrity": integrity,
                "qdrant_snapshot": qdrant_ok,
                "counts": counts,
                "files": files,
                "total_bytes": sum(int(item["size"]) for item in files),
            }
            (destination / "manifest.json").write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            self.container.audit.log(
                "backup_created", target=destination.name, details=counts
            )
            return manifest
        finally:
            self._resume_worker()

    def list_backups(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        if not self.settings.backups_path.exists():
            return items
        for directory in sorted(self.settings.backups_path.iterdir(), reverse=True):
            manifest = directory / "manifest.json"
            if directory.is_dir() and manifest.exists():
                try:
                    data = json.loads(manifest.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    continue
                items.append(data)
        return items

    def get_manifest(self, backup_id: str) -> dict[str, Any]:
        directory = safe_join(self.settings.backups_path, backup_id)
        manifest = directory / "manifest.json"
        if not manifest.is_file():
            raise NotFoundError("Backup no encontrado")
        return json.loads(manifest.read_text(encoding="utf-8"))

    def verify_backup(self, backup_id: str) -> dict[str, Any]:
        manifest = self.get_manifest(backup_id)
        directory = safe_join(self.settings.backups_path, backup_id)
        problems: list[str] = []
        for item in manifest.get("files", []):
            path = safe_join(directory, item["path"])
            if not path.is_file():
                problems.append(f"falta {item['path']}")
                continue
            if _sha256_file(path) != item["sha256"]:
                problems.append(f"hash distinto en {item['path']}")
        db_path = directory / "app.db"
        integrity = "missing"
        if db_path.is_file():
            with sqlite3.connect(str(db_path)) as conn:
                row = conn.execute("PRAGMA integrity_check").fetchone()
                integrity = str(row[0]) if row else "unknown"
        if integrity != "ok":
            problems.append(f"sqlite integrity {integrity}")
        return {
            "backup_id": backup_id,
            "valid": not problems,
            "problems": problems,
            "sqlite_integrity": integrity,
            "files": len(manifest.get("files", [])),
        }

    async def restore_backup(
        self, backup_id: str, target_dir: str | None = None
    ) -> dict[str, Any]:
        manifest = self.get_manifest(backup_id)
        verification = self.verify_backup(backup_id)
        if not verification["valid"]:
            raise ValidationError(
                "El backup no es íntegro", details={"problems": verification["problems"]}
            )
        source = safe_join(self.settings.backups_path, backup_id)
        if target_dir:
            target = safe_join(self.settings.backups_path, "restore", target_dir)
        else:
            stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            target = safe_join(self.settings.backups_path, "restore", f"{backup_id}-{stamp}")
        if target.exists() and any(target.iterdir()):
            raise ValidationError("El directorio de restauración debe estar vacío o no existir")
        target.mkdir(parents=True, exist_ok=True)
        restore_root = (self.settings.backups_path / "restore").resolve()
        if not target.resolve().is_relative_to(restore_root):
            raise ValidationError("La restauración debe realizarse en backups/restore")
        shutil.copy2(source / "app.db", target / "app.db")
        for name in ("library", "assets"):
            source_dir = source / name
            if source_dir.exists():
                shutil.copytree(source_dir, target / name)
        if (source / "qdrant" / "chunks.jsonl").exists():
            shutil.copytree(source / "qdrant", target / "qdrant")
        shutil.copy2(source / "config.json", target / "config.json")
        with sqlite3.connect(str(target / "app.db")) as conn:
            integrity = str(conn.execute("PRAGMA integrity_check").fetchone()[0])
            documents = int(conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0])
            chunks = int(conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])
            entities = int(conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0])
            relations = int(conn.execute("SELECT COUNT(*) FROM relations").fetchone()[0])
        vector_points = 0
        qdrant_file = target / "qdrant" / "chunks.jsonl"
        if qdrant_file.exists():
            with qdrant_file.open(encoding="utf-8") as handle:
                vector_points = sum(1 for _ in handle)
        report = {
            "backup_id": backup_id,
            "target_dir": str(target),
            "sqlite_integrity": integrity,
            "documents": documents,
            "chunks": chunks,
            "entities": entities,
            "relations": relations,
            "vector_points": vector_points,
            "manifest_counts": manifest.get("counts", {}),
            "verified": (
                integrity == "ok"
                and documents == manifest.get("counts", {}).get("documents", documents)
                and chunks == manifest.get("counts", {}).get("chunks", chunks)
            ),
            "note": (
                "Restauración aislada: no se ha modificado la instalación activa. "
                "Los vectores se conservan como snapshot lógico y pueden reindexarse."
            ),
            "restored_at": utcnow(),
        }
        (target / "restore-report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        self.container.audit.log(
            "backup_restored", target=backup_id, details={"target": str(target)}
        )
        return report

    def export_bundle(self, backup_id: str) -> Path:
        source = safe_join(self.settings.backups_path, backup_id)
        if not source.is_dir():
            raise NotFoundError("Backup no encontrado")
        bundle = safe_join(self.settings.backups_path, f"{backup_id}.zip")
        with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in source.rglob("*"):
                if path.is_file():
                    archive.write(path, path.relative_to(source.parent))
        return bundle

    @staticmethod
    def file_checksum(path: Path) -> str:
        return sha256_bytes(path.read_bytes())
