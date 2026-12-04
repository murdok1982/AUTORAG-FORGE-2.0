"""Repositorio de conversaciones, mensajes y citas."""

from __future__ import annotations

import json
from typing import Any

from app.core.errors import NotFoundError
from app.core.utils import new_id, utcnow
from app.db.connection import Database


class ChatRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def create_conversation(
        self, title: str, mode: str = "HYBRID", scope: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        conv_id = new_id("conv")
        now = utcnow()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO conversations(id, title, mode, scope_json, created_at, updated_at)
                VALUES (?,?,?,?,?,?)
                """,
                (conv_id, title[:200], mode, json.dumps(scope or {}), now, now),
            )
        return self.get_conversation(conv_id)

    def get_conversation(self, conv_id: str) -> dict[str, Any]:
        row = self.db.query_one("SELECT * FROM conversations WHERE id=?", (conv_id,))
        if not row:
            raise NotFoundError("Conversación no encontrada")
        conv = dict(row)
        conv["scope"] = json.loads(conv.pop("scope_json") or "{}")
        conv["messages"] = self.messages(conv_id)
        return conv

    def find_conversation(self, conv_id: str) -> dict[str, Any] | None:
        try:
            return self.get_conversation(conv_id)
        except NotFoundError:
            return None

    def list_conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.db.query_all(
            """
            SELECT c.*,
                   (SELECT COUNT(*) FROM messages m WHERE m.conversation_id=c.id) AS message_count
            FROM conversations c ORDER BY updated_at DESC LIMIT ?
            """,
            (limit,),
        )
        for row in rows:
            row["scope"] = json.loads(row.pop("scope_json") or "{}")
        return rows

    def touch(self, conv_id: str, title: str | None = None) -> None:
        with self.db.transaction() as conn:
            if title:
                conn.execute(
                    "UPDATE conversations SET updated_at=?, title=? WHERE id=?",
                    (utcnow(), title[:200], conv_id),
                )
            else:
                conn.execute(
                    "UPDATE conversations SET updated_at=? WHERE id=?", (utcnow(), conv_id)
                )

    def delete_conversation(self, conv_id: str) -> None:
        with self.db.transaction() as conn:
            cursor = conn.execute("DELETE FROM conversations WHERE id=?", (conv_id,))
            if cursor.rowcount == 0:
                raise NotFoundError("Conversación no encontrada")

    def add_message(
        self,
        conv_id: str,
        role: str,
        content: str,
        *,
        mode: str | None = None,
        citations: list[dict[str, Any]] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        message_id = new_id("msg")
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO messages(id, conversation_id, role, content, mode,
                    citations_json, meta_json, created_at) VALUES (?,?,?,?,?,?,?,?)
                """,
                (
                    message_id,
                    conv_id,
                    role,
                    content,
                    mode,
                    json.dumps(citations or [], ensure_ascii=False),
                    json.dumps(meta or {}, ensure_ascii=False),
                    utcnow(),
                ),
            )
            conn.execute(
                "UPDATE conversations SET updated_at=? WHERE id=?", (utcnow(), conv_id)
            )
        return self.get_message(message_id)

    def get_message(self, message_id: str) -> dict[str, Any]:
        row = self.db.query_one("SELECT * FROM messages WHERE id=?", (message_id,))
        if not row:
            raise NotFoundError("Mensaje no encontrado")
        message = dict(row)
        message["citations"] = json.loads(message.pop("citations_json") or "[]")
        message["meta"] = json.loads(message.pop("meta_json") or "{}")
        return message

    def messages(self, conv_id: str) -> list[dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM messages WHERE conversation_id=? ORDER BY rowid ASC", (conv_id,)
        )
        for row in rows:
            row["citations"] = json.loads(row.pop("citations_json") or "[]")
            row["meta"] = json.loads(row.pop("meta_json") or "{}")
        return rows

    def save_citations(self, message_id: str, citations: list[dict[str, Any]]) -> None:
        with self.db.transaction() as conn:
            for citation in citations:
                conn.execute(
                    """
                    INSERT INTO citations(id, message_id, citation_id, doc_id, chunk_id,
                        chapter, page_start, page_end, excerpt, score, valid,
                        chunk_hash, doc_sha256, doc_version, source, verification_json)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        new_id("cit"),
                        message_id,
                        citation["citation_id"],
                        citation["doc_id"],
                        citation["chunk_id"],
                        citation.get("chapter"),
                        citation.get("page_start"),
                        citation.get("page_end"),
                        citation.get("excerpt", "")[:4000],
                        float(citation.get("score", 0.0)),
                        1 if citation.get("valid", True) else 0,
                        citation.get("chunk_hash"),
                        citation.get("doc_sha256"),
                        citation.get("doc_version"),
                        citation.get("source"),
                        json.dumps(
                            citation.get("verification") or {},
                            ensure_ascii=False,
                        ),
                    ),
                )

    def citations(self, message_id: str) -> list[dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM citations WHERE message_id=? ORDER BY citation_id", (message_id,)
        )
        for row in rows:
            row["valid"] = bool(row["valid"])
            if row.get("verification_json"):
                try:
                    row["verification"] = json.loads(row["verification_json"])
                except json.JSONDecodeError:
                    row["verification"] = None
            row.pop("verification_json", None)
        return rows

    def store_citation_verification(
        self, citation_row_id: str, payload: dict[str, Any], valid: bool
    ) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE citations SET verification_json=?, valid=? WHERE id=?",
                (json.dumps(payload, ensure_ascii=False), 1 if valid else 0, citation_row_id),
            )

    def count_queries(self) -> int:
        return int(
            self.db.scalar(
                "SELECT COUNT(*) FROM messages WHERE role='user'"
            )
            or 0
        )
