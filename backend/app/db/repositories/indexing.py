"""Outbox transaccional e inventario de versiones de índice."""

from __future__ import annotations

import json
import random
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.utils import new_id, utcnow
from app.db.connection import Database

ACTIVE_STATUSES = ("pending", "processing", "failed")


def _iso_after(seconds: float) -> str:
    return (datetime.now(UTC) + timedelta(seconds=max(0.0, seconds))).isoformat(
        timespec="seconds"
    )


def _age_seconds(value: str | None) -> float:
    if not value:
        return 0.0
    try:
        created = datetime.fromisoformat(value)
    except ValueError:
        return 0.0
    if created.tzinfo is None:
        created = created.replace(tzinfo=UTC)
    return max(0.0, (datetime.now(UTC) - created).total_seconds())


class OutboxRepository:
    """Outbox idempotente con leases, backoff exponencial y DLQ."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def enqueue(
        self,
        op: str,
        collection: str,
        point_id: str | None,
        payload: dict[str, Any],
        *,
        doc_id: str | None = None,
        generation: int | None = None,
        idempotency_key: str | None = None,
        max_attempts: int = 5,
        delay_seconds: float = 0.0,
    ) -> int:
        now = utcnow()
        next_retry = _iso_after(delay_seconds)
        with self.db.transaction() as conn:
            if idempotency_key:
                existing = conn.execute(
                    "SELECT id, status FROM outbox WHERE idempotency_key=?",
                    (idempotency_key,),
                ).fetchone()
                if existing is not None:
                    if existing["status"] == "dead":
                        conn.execute(
                            """
                            UPDATE outbox SET status='pending', attempts=0, last_error=NULL,
                                next_retry_at=?, updated_at=? WHERE id=?
                            """,
                            (next_retry, now, existing["id"]),
                        )
                    return int(existing["id"])
            cursor = conn.execute(
                """
                INSERT INTO outbox(op, collection, point_id, payload_json, status,
                    attempts, created_at, updated_at, next_retry_at, max_attempts,
                    doc_id, generation, idempotency_key)
                VALUES (?,?,?,?,'pending',0,?,?,?,?,?,?,?)
                """,
                (
                    op,
                    collection,
                    point_id,
                    json.dumps(payload, ensure_ascii=False),
                    now,
                    now,
                    next_retry,
                    max(1, max_attempts),
                    doc_id,
                    generation,
                    idempotency_key,
                ),
            )
            return int(cursor.lastrowid or 0)

    def _decode(self, row: dict[str, Any]) -> dict[str, Any]:
        row["payload"] = json.loads(row.pop("payload_json") or "{}")
        return row

    def pending(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.db.query_all(
            """
            SELECT * FROM outbox
            WHERE status IN ('pending','failed')
            ORDER BY doc_id, generation, id LIMIT ?
            """,
            (limit,),
        )
        return [self._decode(row) for row in rows]

    def release_expired_leases(self) -> int:
        now = utcnow()
        with self.db.transaction() as conn:
            cursor = conn.execute(
                """
                UPDATE outbox
                SET status=CASE WHEN attempts + 1 >= max_attempts THEN 'dead' ELSE 'failed' END,
                    attempts=attempts+1,
                    lease_owner=NULL,
                    lease_until=NULL,
                    next_retry_at=?,
                    updated_at=?,
                    last_error=COALESCE(last_error, 'lease expirado')
                WHERE status='processing' AND lease_until IS NOT NULL AND lease_until < ?
                """,
                (now, now, now),
            )
            return cursor.rowcount

    def claim(
        self,
        *,
        owner: str,
        lease_seconds: int = 120,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Reclama operaciones de forma atómica (BEGIN IMMEDIATE)."""
        self.release_expired_leases()
        now = utcnow()
        lease_until = _iso_after(lease_seconds)
        with self.db.transaction() as conn:
            rows = conn.execute(
                """
                SELECT * FROM outbox
                WHERE status IN ('pending','failed','processing')
                  AND attempts < max_attempts
                  AND COALESCE(next_retry_at, created_at) <= ?
                  AND (status != 'processing' OR lease_until IS NULL OR lease_until < ?)
                ORDER BY doc_id, generation, id
                LIMIT ?
                """,
                (now, now, limit),
            ).fetchall()
            claimed: list[dict[str, Any]] = []
            for row in rows:
                conn.execute(
                    """
                    UPDATE outbox SET status='processing', lease_owner=?,
                        lease_until=?, updated_at=? WHERE id=?
                    """,
                    (owner, lease_until, now, row["id"]),
                )
                record = dict(row)
                record["status"] = "processing"
                record["lease_owner"] = owner
                record["lease_until"] = lease_until
                claimed.append(self._decode(record))
            return claimed

    def mark_done(self, outbox_id: int, *, owner: str | None = None) -> None:
        now = utcnow()
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE outbox SET status='done', processed_at=?, attempts=attempts+1,
                    lease_owner=NULL, lease_until=NULL, updated_at=?, last_error=NULL
                WHERE id=? AND (? IS NULL OR lease_owner=? OR lease_owner IS NULL)
                """,
                (now, now, outbox_id, owner, owner),
            )

    def mark_failed(
        self,
        outbox_id: int,
        error: str,
        *,
        owner: str | None = None,
        base_seconds: float = 2.0,
        max_seconds: float = 300.0,
    ) -> None:
        row = self.db.query_one(
            "SELECT attempts, max_attempts FROM outbox WHERE id=?", (outbox_id,)
        )
        attempts = int((row or {}).get("attempts", 0) or 0) + 1
        max_attempts = int((row or {}).get("max_attempts", 5) or 5)
        delay = min(max_seconds, base_seconds * (2 ** max(0, attempts - 1)))
        delay *= 0.5 + random.random()  # jitter en [0.5, 1.5)
        now = utcnow()
        status = "dead" if attempts >= max_attempts else "failed"
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE outbox SET status=?, last_error=?, attempts=?, next_retry_at=?,
                    lease_owner=NULL, lease_until=NULL, updated_at=?
                WHERE id=? AND (? IS NULL OR lease_owner=? OR lease_owner IS NULL)
                """,
                (
                    status,
                    error[:1000],
                    attempts,
                    _iso_after(delay),
                    now,
                    outbox_id,
                    owner,
                    owner,
                ),
            )

    def dead(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM outbox WHERE status='dead' ORDER BY updated_at, id LIMIT ?",
            (limit,),
        )
        return [self._decode(row) for row in rows]

    def requeue_dead(self, outbox_id: int | None = None) -> int:
        with self.db.transaction() as conn:
            if outbox_id is None:
                cursor = conn.execute(
                    """
                    UPDATE outbox SET status='pending', attempts=0, next_retry_at=?,
                        last_error=NULL, updated_at=? WHERE status='dead'
                    """,
                    (utcnow(), utcnow()),
                )
            else:
                cursor = conn.execute(
                    """
                    UPDATE outbox SET status='pending', attempts=0, next_retry_at=?,
                        last_error=NULL, updated_at=? WHERE id=? AND status='dead'
                    """,
                    (utcnow(), utcnow(), outbox_id),
                )
            return cursor.rowcount

    def stats(self) -> dict[str, Any]:
        rows = self.db.query_all("SELECT status, COUNT(*) AS n FROM outbox GROUP BY status")
        stats: dict[str, Any] = {row["status"]: int(row["n"]) for row in rows}
        stats["pending_total"] = sum(stats.get(name, 0) for name in ACTIVE_STATUSES)
        stats["dead_letters"] = stats.get("dead", 0)
        oldest = self.db.query_one(
            """
            SELECT MIN(created_at) AS oldest FROM outbox
            WHERE status IN ('pending','processing','failed')
            """
        )
        stats["oldest_age_seconds"] = round(
            _age_seconds((oldest or {}).get("oldest")), 1
        )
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
