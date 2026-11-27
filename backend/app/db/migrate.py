"""Runner de migraciones SQL versionadas con checksum."""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime
from pathlib import Path

from app.db.connection import Database

logger = logging.getLogger(__name__)
MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def _checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def migrate(db: Database, migrations_dir: Path | None = None) -> list[str]:
    """Aplica migraciones pendientes en orden. Idempotente."""
    directory = migrations_dir or MIGRATIONS_DIR
    db.initialize()
    with db.transaction() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                checksum TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )
    applied: list[str] = []
    files = sorted(directory.glob("*.sql"))
    with db.connect() as conn:
        rows = conn.execute("SELECT version, checksum FROM schema_migrations").fetchall()
    known = {row["version"]: row["checksum"] for row in rows}
    for path in files:
        version = path.stem
        checksum = _checksum(path)
        if version in known:
            if known[version] != checksum:
                raise RuntimeError(
                    f"La migración {version} cambió después de aplicarse; crea una nueva migración"
                )
            continue
        sql = path.read_text(encoding="utf-8")
        with db.transaction() as conn:
            conn.executescript(sql)
            conn.execute(
                "INSERT INTO schema_migrations(version, checksum, applied_at) VALUES (?,?,?)",
                (version, checksum, datetime.now(UTC).isoformat()),
            )
        applied.append(version)
        logger.info("Migración aplicada", extra={"extra_data": {"version": version}})
    return applied
