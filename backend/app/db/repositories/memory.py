"""Memoria de conocimiento (ENGINE 10).

Memoria local, auditable y controlable. Reglas:

* **Procedencia obligatoria:** toda entrada exige ``provenance`` con al menos
  ``source``. Sin procedencia no se guarda nada.
* **La memoria no es verdad documental:** guarda preguntas, feedback de
  recuperación y referencias; nunca se inyecta como contexto del LLM ni se
  presenta como evidencia. La evidencia original siempre tiene prioridad.
* **Caducidad configurable:** ``ttl_at`` permite expirar entradas; las expiradas
  no se devuelven en búsquedas.
* **Auditoría:** cada alta, uso, expiración u olvido queda en ``memory_events``.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.errors import ValidationError
from app.core.utils import new_id, utcnow
from app.db.connection import Database

MEMORY_KINDS = frozenset(
    {"query", "retrieval_feedback", "entity", "document", "research", "temporal"}
)


def _hash_query(query: str) -> str:
    return hashlib.sha256(" ".join(query.lower().split()).encode("utf-8")).hexdigest()[:32]


def _decode(row: dict[str, Any]) -> dict[str, Any]:
    item = dict(row)
    item["provenance"] = json.loads(item.pop("provenance_json") or "{}")
    return item


class MemoryRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def _event(self, memory_id: str, action: str, detail: dict[str, Any] | None = None) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO memory_events(memory_id, action, detail_json, created_at) "
                "VALUES (?,?,?,?)",
                (memory_id, action, json.dumps(detail or {}, ensure_ascii=False), utcnow()),
            )

    def remember(
        self,
        kind: str,
        content: str,
        *,
        provenance: dict[str, Any],
        doc_id: str | None = None,
        chunk_id: str | None = None,
        confidence: float = 0.0,
        ttl_seconds: int | None = None,
        query: str | None = None,
    ) -> dict[str, Any]:
        if kind not in MEMORY_KINDS:
            raise ValidationError(
                "Tipo de memoria no soportado", details={"supported": sorted(MEMORY_KINDS)}
            )
        if not isinstance(provenance, dict) or not provenance.get("source"):
            raise ValidationError("La memoria exige procedencia con 'source'")
        if not content.strip():
            raise ValidationError("La memoria no puede estar vacía")
        memory_id = new_id("mem")
        now = utcnow()
        ttl_at = None
        if ttl_seconds is not None:
            if ttl_seconds <= 0:
                raise ValidationError("El TTL debe ser positivo")
            ttl_at = (datetime.now(UTC) + timedelta(seconds=ttl_seconds)).isoformat()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO knowledge_memory(
                    id, kind, content, provenance_json, doc_id, chunk_id, query_hash,
                    confidence, ttl_at, status, uses, created_at, last_used_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    memory_id,
                    kind,
                    content.strip()[:4000],
                    json.dumps(provenance, ensure_ascii=False, sort_keys=True),
                    doc_id,
                    chunk_id,
                    _hash_query(query) if query else None,
                    max(0.0, min(1.0, float(confidence))),
                    ttl_at,
                    "active",
                    0,
                    now,
                    now,
                ),
            )
        self._event(memory_id, "created", {"kind": kind, "source": provenance.get("source")})
        return self.get(memory_id)

    def get(self, memory_id: str) -> dict[str, Any]:
        from app.core.errors import NotFoundError

        row = self.db.query_one("SELECT * FROM knowledge_memory WHERE id=?", (memory_id,))
        if not row:
            raise NotFoundError("Entrada de memoria no encontrada")
        return _decode(row)

    def search(
        self,
        query: str,
        *,
        kind: str | None = None,
        limit: int = 20,
        include_expired: bool = False,
    ) -> list[dict[str, Any]]:
        escaped = query[:120].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        clauses = ["status='active'", "content LIKE ? ESCAPE '\\'"]
        params: list[Any] = [f"%{escaped}%"]
        if kind:
            clauses.append("kind=?")
            params.append(kind)
        if not include_expired:
            clauses.append("(ttl_at IS NULL OR ttl_at > ?)")
            params.append(utcnow())
        params.append(limit)
        rows = self.db.query_all(
            f"SELECT * FROM knowledge_memory WHERE {' AND '.join(clauses)} "
            "ORDER BY last_used_at DESC, created_at DESC LIMIT ?",
            tuple(params),
        )
        return [_decode(row) for row in rows]

    def items(self, *, kind: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if kind:
            rows = self.db.query_all(
                "SELECT * FROM knowledge_memory WHERE kind=? ORDER BY created_at DESC LIMIT ?",
                (kind, limit),
            )
        else:
            rows = self.db.query_all(
                "SELECT * FROM knowledge_memory ORDER BY created_at DESC LIMIT ?", (limit,)
            )
        return [_decode(row) for row in rows]

    def touch(self, memory_id: str) -> dict[str, Any]:
        self.get(memory_id)
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE knowledge_memory SET uses=uses+1, last_used_at=? WHERE id=?",
                (utcnow(), memory_id),
            )
        self._event(memory_id, "used")
        return self.get(memory_id)

    def forget(self, memory_id: str, *, reason: str = "manual") -> dict[str, Any]:
        self.get(memory_id)
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE knowledge_memory SET status='deleted' WHERE id=?", (memory_id,)
            )
        self._event(memory_id, "forgotten", {"reason": reason})
        return self.get(memory_id)

    def expire(self) -> int:
        now = utcnow()
        rows = self.db.query_all(
            "SELECT id FROM knowledge_memory WHERE status='active' "
            "AND ttl_at IS NOT NULL AND ttl_at <= ?",
            (now,),
        )
        if not rows:
            return 0
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE knowledge_memory SET status='expired' WHERE status='active' "
                "AND ttl_at IS NOT NULL AND ttl_at <= ?",
                (now,),
            )
        for row in rows:
            self._event(row["id"], "expired")
        return len(rows)

    def events(self, memory_id: str, limit: int = 50) -> list[dict[str, Any]]:
        self.get(memory_id)
        rows = self.db.query_all(
            "SELECT * FROM memory_events WHERE memory_id=? ORDER BY id DESC LIMIT ?",
            (memory_id, limit),
        )
        for row in rows:
            row["detail"] = json.loads(row.pop("detail_json") or "{}")
        return [dict(row) for row in rows]

    def stats(self) -> dict[str, Any]:
        rows = self.db.query_all(
            "SELECT kind, status, COUNT(*) AS total FROM knowledge_memory "
            "GROUP BY kind, status"
        )
        by_kind: dict[str, dict[str, int]] = {}
        for row in rows:
            by_kind.setdefault(row["kind"], {})[row["status"]] = int(row["total"])
        total = sum(sum(statuses.values()) for statuses in by_kind.values())
        return {"by_kind": by_kind, "total": total}

    def record_query(
        self,
        question: str,
        *,
        conversation_id: str | None,
        message_id: str | None,
        citation_ids: list[str],
        intent: str | None = None,
    ) -> dict[str, Any]:
        """Registra la consulta como memoria de recuperación, no como evidencia."""
        return self.remember(
            "query",
            " ".join(question.split())[:2000],
            provenance={
                "source": "rag_query",
                "conversation_id": conversation_id,
                "message_id": message_id,
                "citation_ids": citation_ids[:20],
                "intent": intent,
            },
            query=question,
        )


def record_feedback(
    repo: MemoryRepository,
    *,
    question: str,
    doc_ids: list[str],
    helpful: bool,
    note: str | None = None,
) -> dict[str, Any]:
    return repo.remember(
        "retrieval_feedback",
        note or ("Resultado útil" if helpful else "Resultado no útil"),
        provenance={
            "source": "user_feedback",
            "doc_ids": doc_ids[:20],
            "helpful": helpful,
        },
        confidence=1.0 if helpful else 0.0,
        query=question,
    )
