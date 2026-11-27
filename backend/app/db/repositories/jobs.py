"""Cola persistente de trabajos con leases, heartbeats y dead-letter queue."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.errors import NotFoundError
from app.core.utils import new_id, utcnow
from app.db.connection import Database


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds")


class JobRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def create(
        self,
        *,
        job_type: str,
        doc_id: str | None = None,
        payload: dict[str, Any] | None = None,
        priority: int = 100,
        max_attempts: int = 5,
    ) -> dict[str, Any]:
        job_id = new_id("job")
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO jobs(id, type, status, priority, doc_id, payload_json,
                    max_attempts, created_at)
                VALUES (?,?,'queued',?,?,?,?,?)
                """,
                (
                    job_id,
                    job_type,
                    priority,
                    doc_id,
                    json.dumps(payload or {}, ensure_ascii=False),
                    max_attempts,
                    utcnow(),
                ),
            )
        return self.get(job_id)

    def get(self, job_id: str) -> dict[str, Any]:
        row = self.db.query_one("SELECT * FROM jobs WHERE id = ?", (job_id,))
        if not row:
            raise NotFoundError("Job no encontrado")
        return self._decode(row)

    def list_jobs(
        self, *, status: str | None = None, page: int = 1, page_size: int = 25
    ) -> tuple[list[dict[str, Any]], int]:
        where = "WHERE status = ?" if status else ""
        params: tuple[Any, ...] = (status,) if status else ()
        total = int(self.db.scalar(f"SELECT COUNT(*) FROM jobs {where}", params) or 0)
        rows = self.db.query_all(
            f"SELECT * FROM jobs {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (*params, page_size, (page - 1) * page_size),
        )
        return [self._decode(row) for row in rows], total

    def claim_next(self, owner: str, lease_seconds: int) -> dict[str, Any] | None:
        now = datetime.now(UTC)
        lease_until = _iso(now + timedelta(seconds=lease_seconds))
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT * FROM jobs
                WHERE status = 'queued' AND cancel_requested = 0
                  AND (next_attempt_at IS NULL OR next_attempt_at <= ?)
                ORDER BY priority ASC, created_at ASC LIMIT 1
                """,
                (_iso(now),),
            ).fetchone()
            if not row:
                return None
            conn.execute(
                """
                UPDATE jobs SET status='running', lease_owner=?, lease_expires_at=?,
                    heartbeat_at=?, started_at=COALESCE(started_at, ?), attempts=attempts+1
                WHERE id=? AND status='queued'
                """,
                (owner, lease_until, _iso(now), _iso(now), row["id"]),
            )
            updated = conn.execute("SELECT * FROM jobs WHERE id = ?", (row["id"],)).fetchone()
        return self._decode(dict(updated)) if updated else None

    def heartbeat(self, job_id: str, owner: str, lease_seconds: int) -> bool:
        now = datetime.now(UTC)
        with self.db.transaction() as conn:
            cursor = conn.execute(
                """
                UPDATE jobs SET heartbeat_at=?, lease_expires_at=?
                WHERE id=? AND lease_owner=? AND status='running'
                """,
                (_iso(now), _iso(now + timedelta(seconds=lease_seconds)), job_id, owner),
            )
            return cursor.rowcount > 0

    def complete(self, job_id: str, result: dict[str, Any] | None = None) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE jobs SET status='completed', finished_at=?, result_json=?,
                    error=NULL, lease_owner=NULL, lease_expires_at=NULL
                WHERE id=?
                """,
                (utcnow(), json.dumps(result or {}, ensure_ascii=False), job_id),
            )

    def fail(
        self, job_id: str, error: str, *, retry_limit: int | None = None
    ) -> str:
        job = self.get(job_id)
        limit = retry_limit or int(job["max_attempts"])
        attempts = int(job["attempts"])
        if attempts >= limit:
            with self.db.transaction() as conn:
                conn.execute(
                    """
                    UPDATE jobs SET status='dead', error=?, finished_at=?,
                        lease_owner=NULL, lease_expires_at=NULL
                    WHERE id=?
                    """,
                    (error[:2000], utcnow(), job_id),
                )
                conn.execute(
                    """
                    INSERT INTO dead_letters(id, job_id, doc_id, error, payload_json, created_at)
                    VALUES (?,?,?,?,?,?)
                    """,
                    (
                        new_id("dlq"),
                        job_id,
                        job.get("doc_id"),
                        error[:2000],
                        json.dumps(job.get("payload", {}), ensure_ascii=False),
                        utcnow(),
                    ),
                )
            return "dead"
        delay_seconds = min(300, 5 * (2 ** max(0, attempts - 1)))
        next_attempt = _iso(datetime.now(UTC) + timedelta(seconds=delay_seconds))
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE jobs SET status='queued', error=?, next_attempt_at=?,
                    lease_owner=NULL, lease_expires_at=NULL
                WHERE id=?
                """,
                (error[:2000], next_attempt, job_id),
            )
        return "queued"

    def recover_expired(self, retry_limit: int) -> dict[str, int]:
        now = _iso(datetime.now(UTC))
        rows = self.db.query_all(
            "SELECT * FROM jobs WHERE status='running' "
            "AND lease_expires_at IS NOT NULL AND lease_expires_at < ?",
            (now,),
        )
        recovered = 0
        dead = 0
        for row in rows:
            if int(row["cancel_requested"]) == 1:
                with self.db.transaction() as conn:
                    conn.execute(
                        "UPDATE jobs SET status='cancelled', finished_at=? WHERE id=?",
                        (utcnow(), row["id"]),
                    )
                recovered += 1
            elif int(row["attempts"]) >= retry_limit:
                self.fail(
                    row["id"],
                    "Lease expirado y límite de reintentos alcanzado",
                    retry_limit=retry_limit,
                )
                dead += 1
            else:
                with self.db.transaction() as conn:
                    conn.execute(
                        """
                        UPDATE jobs SET status='queued', lease_owner=NULL, lease_expires_at=NULL,
                            next_attempt_at=? WHERE id=?
                        """,
                        (_iso(datetime.now(UTC)), row["id"]),
                    )
                recovered += 1
        return {"recovered": recovered, "dead": dead}

    def request_cancel(self, job_id: str) -> dict[str, Any]:
        job = self.get(job_id)
        if job["status"] in {"completed", "failed", "dead", "cancelled"}:
            return job
        with self.db.transaction() as conn:
            conn.execute("UPDATE jobs SET cancel_requested=1 WHERE id=?", (job_id,))
        return self.get(job_id)

    def retry(self, job_id: str) -> dict[str, Any]:
        self.get(job_id)
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE jobs SET status='queued', cancel_requested=0, next_attempt_at=NULL,
                    lease_owner=NULL, lease_expires_at=NULL, error=NULL, finished_at=NULL
                WHERE id=?
                """,
                (job_id,),
            )
        return self.get(job_id)

    def mark_cancelled(self, job_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE jobs SET status='cancelled', finished_at=?, lease_owner=NULL, "
                "lease_expires_at=NULL WHERE id=?",
                (utcnow(), job_id),
            )

    def stats(self) -> dict[str, Any]:
        rows = self.db.query_all("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status")
        counts = {row["status"]: row["n"] for row in rows}
        stages = self.db.query_all(
            "SELECT stage, status, COUNT(*) AS n FROM job_stages GROUP BY stage, status"
        )
        return {
            "total": sum(counts.values()),
            "by_status": counts,
            "queued": counts.get("queued", 0),
            "running": counts.get("running", 0),
            "errors": counts.get("failed", 0) + counts.get("dead", 0),
            "stages": [
                {"stage": row["stage"], "status": row["status"], "count": row["n"]}
                for row in stages
            ],
            "dead_letters": int(self.db.scalar("SELECT COUNT(*) FROM dead_letters") or 0),
        }

    # --- Etapas / checkpoints ---
    def upsert_stage(
        self,
        job_id: str,
        stage: str,
        *,
        status: str,
        version: str | None = None,
        checkpoint: dict[str, Any] | None = None,
        error: str | None = None,
        duration_ms: int | None = None,
    ) -> None:
        now = utcnow()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO job_stages(id, job_id, stage, status, started_at, finished_at,
                    duration_ms, checkpoint_json, error, version)
                VALUES (?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(job_id, stage) DO UPDATE SET
                    status=excluded.status,
                    started_at=COALESCE(job_stages.started_at, excluded.started_at),
                    finished_at=excluded.finished_at,
                    duration_ms=excluded.duration_ms,
                    checkpoint_json=excluded.checkpoint_json,
                    error=excluded.error,
                    version=excluded.version,
                    attempt=job_stages.attempt + 1
                """,
                (
                    new_id("stg"),
                    job_id,
                    stage,
                    status,
                    now if status == "running" else None,
                    now if status in {"done", "failed", "skipped"} else None,
                    duration_ms,
                    json.dumps(checkpoint or {}, ensure_ascii=False),
                    error,
                    version,
                ),
            )

    def stage_status(self, job_id: str, stage: str) -> str | None:
        row = self.db.query_one(
            "SELECT status FROM job_stages WHERE job_id=? AND stage=?", (job_id, stage)
        )
        return str(row["status"]) if row else None

    def stage_version(self, job_id: str, stage: str) -> str | None:
        row = self.db.query_one(
            "SELECT version FROM job_stages WHERE job_id=? AND stage=?", (job_id, stage)
        )
        return str(row["version"]) if row and row["version"] else None

    def stages(self, job_id: str) -> list[dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM job_stages WHERE job_id=? ORDER BY started_at ASC", (job_id,)
        )
        result = []
        for row in rows:
            row["checkpoint"] = json.loads(row.pop("checkpoint_json") or "{}")
            result.append(row)
        return result

    # --- Eventos ---
    def add_event(
        self,
        *,
        job_id: str | None,
        doc_id: str | None,
        stage: str,
        message: str,
        level: str = "info",
        data: dict[str, Any] | None = None,
    ) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO ingestion_events(job_id, doc_id, stage, level, message,
                    data_json, created_at)
                VALUES (?,?,?,?,?,?,?)
                """,
                (
                    job_id,
                    doc_id,
                    stage,
                    level,
                    message[:1000],
                    json.dumps(data or {}, ensure_ascii=False),
                    utcnow(),
                ),
            )

    def events(self, *, job_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        if job_id:
            rows = self.db.query_all(
                "SELECT * FROM ingestion_events WHERE job_id=? ORDER BY id DESC LIMIT ?",
                (job_id, limit),
            )
        else:
            rows = self.db.query_all(
                "SELECT * FROM ingestion_events ORDER BY id DESC LIMIT ?", (limit,)
            )
        for row in rows:
            row["data"] = json.loads(row.pop("data_json") or "{}")
        return list(reversed(rows))

    @staticmethod
    def _decode(row: dict[str, Any]) -> dict[str, Any]:
        row["payload"] = json.loads(row.get("payload_json") or "{}")
        row["result"] = json.loads(row.get("result_json") or "{}")
        row.pop("payload_json", None)
        row.pop("result_json", None)
        row["cancel_requested"] = bool(row.get("cancel_requested"))
        return row
