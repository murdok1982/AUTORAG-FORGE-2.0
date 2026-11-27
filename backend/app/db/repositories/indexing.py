"""Outbox transaccional e inventario de versiones de índice."""

from __future__ import annotations

import json
from typing import Any

from app.core.utils import new_id, utcnow
from app.db.connection import Database


class OutboxRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def enqueue(
        self,
        op: str,
        collection: str,
        point_id: str | None,
        payload: dict[str, Any],
    ) -> int:
        with self.db.transaction() as conn:
            cursor = conn.execute(
                """
                INSERT INTO outbox(op, collection, point_id, payload_json, status, created_at)
                VALUES (?,?,?,?,'pending',?)
                """,
                (op, collection, point_id, json.dumps(payload, ensure_ascii=False), utcnow()),
            )
            return int(cursor.lastrowid or 0)

    def pending(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM outbox WHERE status IN ('pending','failed') ORDER BY id LIMIT ?",
            (limit,),
        )
        for row in rows:
            row["payload"] = json.loads(row.pop("payload_json") or "{}")
        return rows

    def mark_done(self, outbox_id: int) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE outbox SET status='done', processed_at=?, attempts=attempts+1 WHERE id=?",
                (utcnow(), outbox_id),
            )

    def mark_failed(self, outbox_id: int, error: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE outbox SET status='failed', last_error=?, attempts=attempts+1 WHERE id=?",
                (error[:1000], outbox_id),
            )

    def stats(self) -> dict[str, int]:
        rows = self.db.query_all("SELECT status, COUNT(*) AS n FROM outbox GROUP BY status")
        stats = {row["status"]: int(row["n"]) for row in rows}
        stats["pending_total"] = stats.get("pending", 0) + stats.get("failed", 0)
        return stats

    def clear_done(self, older_than: str | None = None) -> int:
        with self.db.transaction() as conn:
            if older_than:
                cursor = conn.execute(
                    "DELETE FROM outbox WHERE status='done' AND processed_at < ?", (older_than,)
                )
            else:
                cursor = conn.execute("DELETE FROM outbox WHERE status='done'")
            return cursor.rowcount


class IndexVersionRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def ensure(
        self,
        *,
        kind: str,
        version: str,
        collection: str | None = None,
        dim: int | None = None,
        model: str | None = None,
        status: str = "active",
    ) -> dict[str, Any]:
        existing = self.db.query_one(
            "SELECT * FROM index_versions WHERE kind=? AND version=?", (kind, version)
        )
        if existing:
            return dict(existing)
        version_id = new_id("idx")
        with self.db.transaction() as conn:
            if status == "active":
                conn.execute(
                    "UPDATE index_versions SET status='inactive' "
                    "WHERE kind=? AND status='active'",
                    (kind,),
                )
            conn.execute(
                """
                INSERT INTO index_versions(id, kind, version, collection, dim, model, status,
                    created_at, activated_at) VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (
                    version_id,
                    kind,
                    version,
                    collection,
                    dim,
                    model,
                    status,
                    utcnow(),
                    utcnow() if status == "active" else None,
                ),
            )
        return dict(
            self.db.query_one("SELECT * FROM index_versions WHERE id=?", (version_id,)) or {}
        )

    def active(self, kind: str) -> dict[str, Any] | None:
        row = self.db.query_one(
            "SELECT * FROM index_versions WHERE kind=? AND status='active' "
            "ORDER BY activated_at DESC LIMIT 1",
            (kind,),
        )
        return dict(row) if row else None

    def activate(self, kind: str, version: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE index_versions SET status='inactive' WHERE kind=? AND status='active'",
                (kind,),
            )
            conn.execute(
                "UPDATE index_versions SET status='active', activated_at=? "
                "WHERE kind=? AND version=?",
                (utcnow(), kind, version),
            )

    def list(self, kind: str | None = None) -> list[dict[str, Any]]:
        if kind:
            return self.db.query_all(
                "SELECT * FROM index_versions WHERE kind=? ORDER BY created_at DESC", (kind,)
            )
        return self.db.query_all("SELECT * FROM index_versions ORDER BY created_at DESC")
