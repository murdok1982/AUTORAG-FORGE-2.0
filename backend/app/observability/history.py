"""Histórico de métricas locales para el centro de observabilidad.

Solo se persisten métricas agregadas (conteos, recursos, estados) y nunca
nombres de documentos, prompts, respuestas ni secretos.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.utils import utcnow
from app.db.connection import Database

MAX_SAMPLES = 5000
MIN_INTERVAL_SECONDS = 30


class MetricsHistory:
    def __init__(self, db: Database) -> None:
        self.db = db

    def maybe_record(self, metrics: dict[str, Any]) -> bool:
        """Registra como máximo una muestra cada ``MIN_INTERVAL_SECONDS``."""
        last = self.db.query_one(
            "SELECT captured_at FROM metric_samples ORDER BY id DESC LIMIT 1"
        )
        if last:
            try:
                captured = datetime.fromisoformat(str(last["captured_at"]))
                if datetime.now(UTC) - captured < timedelta(seconds=MIN_INTERVAL_SECONDS):
                    return False
            except ValueError:
                pass
        self.record(metrics)
        return True

    def record(self, metrics: dict[str, Any]) -> None:
        payload = json.dumps(metrics, ensure_ascii=False)[:20000]
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO metric_samples(captured_at, metrics_json) VALUES (?,?)",
                (utcnow(), payload),
            )
            conn.execute(
                "DELETE FROM metric_samples WHERE id NOT IN "
                "(SELECT id FROM metric_samples ORDER BY id DESC LIMIT ?)",
                (MAX_SAMPLES,),
            )

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT captured_at, metrics_json FROM metric_samples ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 1000)),),
        )
        samples: list[dict[str, Any]] = []
        for row in rows:
            try:
                metrics = json.loads(row["metrics_json"])
            except json.JSONDecodeError:
                continue
            samples.append({"captured_at": row["captured_at"], "metrics": metrics})
        return samples

    def count(self) -> int:
        return int(self.db.scalar("SELECT COUNT(*) FROM metric_samples") or 0)
