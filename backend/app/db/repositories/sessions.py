"""Sesiones administrativas locales con cookie HttpOnly y protección CSRF.

Nunca se guarda el token de sesión ni el token CSRF en claro: la tabla solo
contiene ``sha256`` de ambos. La cookie se emite HttpOnly + SameSite=Strict y
las operaciones mutantes autenticadas por cookie exigen la cabecera
``X-CSRF-Token`` (double submit con verificación en servidor).
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.utils import new_id
from app.db.connection import Database

SESSION_COOKIE = "autorag_session"
CSRF_HEADER = "X-CSRF-Token"
TOKEN_BYTES = 32


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(value: datetime) -> str:
    return value.isoformat()


class SessionRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def create(
        self,
        *,
        ttl_minutes: int,
        ip: str | None = None,
        user_agent: str | None = None,
    ) -> dict[str, Any]:
        token = secrets.token_urlsafe(TOKEN_BYTES)
        csrf_token = secrets.token_urlsafe(TOKEN_BYTES)
        session_id = new_id("ses")
        now = _now()
        expires = now + timedelta(minutes=max(1, ttl_minutes))
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO admin_sessions(
                    id, token_hash, csrf_hash, created_at, last_seen_at,
                    expires_at, revoked_at, ip, user_agent
                ) VALUES (?,?,?,?,?,?,NULL,?,?)
                """,
                (
                    session_id,
                    _hash(token),
                    _hash(csrf_token),
                    _iso(now),
                    _iso(now),
                    _iso(expires),
                    (ip or "")[:64],
                    (user_agent or "")[:300],
                ),
            )
        return {
            "id": session_id,
            "token": token,
            "csrf_token": csrf_token,
            "expires_at": _iso(expires),
        }

    def find_valid(self, token: str) -> dict[str, Any] | None:
        if not token or len(token) > 256:
            return None
        token_hash = _hash(token)
        row = self.db.query_one(
            "SELECT * FROM admin_sessions WHERE token_hash = ?", (token_hash,)
        )
        if not row:
            return None
        if row.get("revoked_at"):
            return None
        if str(row["expires_at"]) <= _iso(_now()):
            return None
        if not secrets.compare_digest(str(row["token_hash"]), token_hash):
            return None
        return row

    def verify_csrf(self, row: dict[str, Any], csrf_token: str) -> bool:
        if not csrf_token or len(csrf_token) > 256:
            return False
        return secrets.compare_digest(str(row.get("csrf_hash", "")), _hash(csrf_token))

    def touch(self, session_id: str) -> None:
        self.db.execute(
            "UPDATE admin_sessions SET last_seen_at = ? WHERE id = ?",
            (_iso(_now()), session_id),
        )

    def rotate(self, row: dict[str, Any], *, ttl_minutes: int) -> dict[str, Any]:
        self.revoke_by_id(str(row["id"]))
        return self.create(
            ttl_minutes=ttl_minutes,
            ip=str(row.get("ip") or ""),
            user_agent=str(row.get("user_agent") or ""),
        )

    def revoke_by_id(self, session_id: str) -> None:
        self.db.execute(
            "UPDATE admin_sessions SET revoked_at = ? "
            "WHERE id = ? AND revoked_at IS NULL",
            (_iso(_now()), session_id),
        )

    def revoke_token(self, token: str) -> bool:
        row = self.find_valid(token)
        if row is None:
            return False
        self.revoke_by_id(str(row["id"]))
        return True

    def revoke_all(self, *, keep_id: str | None = None) -> int:
        if keep_id:
            return self.db.execute(
                "UPDATE admin_sessions SET revoked_at = ? "
                "WHERE revoked_at IS NULL AND id != ?",
                (_iso(_now()), keep_id),
            )
        return self.db.execute(
            "UPDATE admin_sessions SET revoked_at = ? WHERE revoked_at IS NULL",
            (_iso(_now()),),
        )

    def purge_expired(self) -> int:
        return self.db.execute(
            "DELETE FROM admin_sessions WHERE expires_at < ? OR revoked_at IS NOT NULL",
            (_iso(_now()),),
        )

    def list_active(self) -> list[dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT id, created_at, last_seen_at, expires_at, ip, user_agent "
            "FROM admin_sessions WHERE revoked_at IS NULL AND expires_at > ? "
            "ORDER BY last_seen_at DESC",
            (_iso(_now()),),
        )
        return rows

    def stats(self) -> dict[str, int]:
        row = self.db.query_one(
            """
            SELECT
                SUM(CASE WHEN revoked_at IS NULL AND expires_at > ? THEN 1 ELSE 0 END) AS active,
                SUM(CASE WHEN revoked_at IS NOT NULL THEN 1 ELSE 0 END) AS revoked,
                COUNT(*) AS total
            FROM admin_sessions
            """,
            (_iso(_now()),),
        )
        return {
            "active": int((row or {}).get("active") or 0),
            "revoked": int((row or {}).get("revoked") or 0),
            "total": int((row or {}).get("total") or 0),
        }
