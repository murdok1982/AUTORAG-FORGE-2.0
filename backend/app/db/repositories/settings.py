"""Repositorio de configuración runtime, registro de modelos y auditoría."""

from __future__ import annotations

import json
from typing import Any

from app.core.utils import new_id, utcnow
from app.db.connection import Database

DEFAULT_SETTINGS: dict[str, Any] = {
    "chat_model": "",
    "embed_model": "",
    "vlm_model": "",
    "rerank_model": "",
    "vlm_enabled": "auto",
    "ocr_enabled": True,
    "resource_profile": "BALANCED",
    "rag_top_k": 8,
    "crosslink_threshold": 0.78,
}


class SettingsRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, key: str, default: Any = None) -> Any:
        row = self.db.query_one("SELECT value_json FROM settings WHERE key = ?", (key,))
        if not row:
            return DEFAULT_SETTINGS.get(key, default)
        try:
            return json.loads(row["value_json"])
        except json.JSONDecodeError:
            return default

    def set(self, key: str, value: Any) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO settings(key, value_json, updated_at) VALUES (?,?,?)
                ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json,
                    updated_at=excluded.updated_at
                """,
                (key, json.dumps(value, ensure_ascii=False), utcnow()),
            )

    def all(self) -> dict[str, Any]:
        rows = self.db.query_all("SELECT key, value_json FROM settings")
        values: dict[str, Any] = dict(DEFAULT_SETTINGS)
        for row in rows:
            try:
                values[row["key"]] = json.loads(row["value_json"])
            except json.JSONDecodeError:
                continue
        return values

    def register_model(
        self,
        role: str,
        model: str,
        *,
        dim: int | None = None,
        available: bool = False,
        meta: dict[str, Any] | None = None,
    ) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO model_registry(id, role, model, dim, available, last_checked, meta_json)
                VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(role, model) DO UPDATE SET
                    dim=excluded.dim, available=excluded.available,
                    last_checked=excluded.last_checked, meta_json=excluded.meta_json
                """,
                (
                    new_id("mdl"),
                    role,
                    model,
                    dim,
                    1 if available else 0,
                    utcnow(),
                    json.dumps(meta or {}, ensure_ascii=False),
                ),
            )

    def models(self) -> list[dict[str, Any]]:
        rows = self.db.query_all("SELECT * FROM model_registry ORDER BY role, model")
        for row in rows:
            row["available"] = bool(row["available"])
            row["meta"] = json.loads(row.pop("meta_json") or "{}")
        return rows


class AuditRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def log(
        self,
        action: str,
        *,
        target: str | None = None,
        details: dict[str, Any] | None = None,
        ip: str | None = None,
        actor: str = "local",
    ) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO audit_log(actor, action, target, details_json, ip, created_at)
                VALUES (?,?,?,?,?,?)
                """,
                (
                    actor,
                    action,
                    target,
                    json.dumps(details or {}, ensure_ascii=False),
                    ip,
                    utcnow(),
                ),
            )

    def recent(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
        )
        for row in rows:
            row["details"] = json.loads(row.pop("details_json") or "{}")
        return rows
