"""Repositorio de chunks y búsqueda léxica BM25 (FTS5)."""

from __future__ import annotations

import re
from typing import Any

from app.core.errors import NotFoundError
from app.db.connection import Database

_FTS_TOKEN = re.compile(r"[\w]+", re.UNICODE)


def build_fts_query(query: str) -> str:
    """Convierte texto libre en una consulta FTS5 segura (sin operadores crudos)."""
    tokens = [token for token in _FTS_TOKEN.findall(query) if len(token) > 1]
    if not tokens:
        tokens = _FTS_TOKEN.findall(query)
    if not tokens:
        return ""
    return " OR ".join(f'"{token}"*' for token in tokens[:24])


class ChunkRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def bulk_insert(self, chunks: list[dict[str, Any]]) -> int:
        if not chunks:
            return 0
        with self.db.transaction() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO chunks(
                    id, doc_id, version, chapter_id, section, page_start, page_end,
                    chunk_type, char_start, char_end, token_count, content_hash,
                    parser_version, chunking_version, ordinal, content
                ) VALUES (:id,:doc_id,:version,:chapter_id,:section,:page_start,:page_end,
                    :chunk_type,:char_start,:char_end,:token_count,:content_hash,
                    :parser_version,:chunking_version,:ordinal,:content)
                """,
                chunks,
            )
        return len(chunks)

    def delete_by_doc(self, doc_id: str) -> int:
        with self.db.transaction() as conn:
            cursor = conn.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))
            return cursor.rowcount

    def delete(self, chunk_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM chunks WHERE id = ?", (chunk_id,))

    def get(self, chunk_id: str) -> dict[str, Any]:
        row = self.db.query_one("SELECT * FROM chunks WHERE id = ?", (chunk_id,))
        if not row:
            raise NotFoundError("Chunk no encontrado")
        return row

    def find(self, chunk_id: str) -> dict[str, Any] | None:
        return self.db.query_one("SELECT * FROM chunks WHERE id = ?", (chunk_id,))

    def by_doc(self, doc_id: str, *, page: int = 1, page_size: int = 100) -> tuple[list[dict], int]:
        total = int(
            self.db.scalar("SELECT COUNT(*) FROM chunks WHERE doc_id = ?", (doc_id,)) or 0
        )
        rows = self.db.query_all(
            "SELECT * FROM chunks WHERE doc_id = ? ORDER BY ordinal LIMIT ? OFFSET ?",
            (doc_id, page_size, (page - 1) * page_size),
        )
        return rows, total

    def by_ids(self, chunk_ids: list[str]) -> dict[str, dict[str, Any]]:
        if not chunk_ids:
            return {}
        placeholders = ",".join("?" for _ in chunk_ids)
        rows = self.db.query_all(
            f"SELECT * FROM chunks WHERE id IN ({placeholders})", tuple(chunk_ids)
        )
        return {row["id"]: row for row in rows}

    def count(self, doc_id: str | None = None) -> int:
        if doc_id:
            return int(
                self.db.scalar("SELECT COUNT(*) FROM chunks WHERE doc_id = ?", (doc_id,)) or 0
            )
        return int(self.db.scalar("SELECT COUNT(*) FROM chunks") or 0)

    def count_by_type(self) -> dict[str, int]:
        rows = self.db.query_all("SELECT chunk_type, COUNT(*) AS n FROM chunks GROUP BY chunk_type")
        return {row["chunk_type"]: row["n"] for row in rows}

    def bm25(
        self,
        query: str,
        *,
        limit: int = 40,
        doc_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        fts_query = build_fts_query(query)
        if not fts_query:
            return []
        params: list[Any] = [fts_query]
        doc_filter = ""
        if doc_ids is not None:
            if not doc_ids:
                return []
            placeholders = ",".join("?" for _ in doc_ids)
            doc_filter = f" AND c.doc_id IN ({placeholders})"
            params.extend(doc_ids)
        params.append(limit)
        try:
            rows = self.db.query_all(
                f"""
                SELECT c.*, bm25(chunks_fts) AS rank
                FROM chunks_fts f
                JOIN chunks c ON c.id = f.chunk_id
                WHERE chunks_fts MATCH ?{doc_filter}
                ORDER BY rank ASC, c.id ASC
                LIMIT ?
                """,
                tuple(params),
            )
        except Exception:
            # Consulta FTS malformada: degradar a LIKE determinista respetando el scope.
            escaped = query[:120].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            like = f"%{escaped}%"
            fallback_params: list[Any] = [like]
            fallback_filter = ""
            if doc_ids is not None:
                if not doc_ids:
                    return []
                placeholders = ",".join("?" for _ in doc_ids)
                fallback_filter = f" AND doc_id IN ({placeholders})"
                fallback_params.extend(doc_ids)
            fallback_params.append(limit)
            rows = self.db.query_all(
                f"SELECT *, 0.0 AS rank FROM chunks WHERE content LIKE ? ESCAPE '\\'"
                f"{fallback_filter} ORDER BY id LIMIT ?",
                tuple(fallback_params),
            )
        for row in rows:
            row["score"] = -float(row.get("rank") or 0.0)
        return rows

    def page_text(self, doc_id: str, page_number: int) -> dict[str, Any]:
        rows = self.db.query_all(
            """
            SELECT page_start, page_end, content, chunk_type FROM chunks
            WHERE doc_id = ? AND (page_start <= ? AND page_end >= ?)
            ORDER BY ordinal
            """,
            (doc_id, page_number, page_number),
        )
        if not rows:
            return {"page": page_number, "content": "", "chunks": 0}
        return {
            "page": page_number,
            "content": "\n\n".join(row["content"] for row in rows),
            "chunks": len(rows),
        }

    def search_titles(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        pattern = f"%{query}%"
        return self.db.query_all(
            "SELECT DISTINCT section FROM chunks WHERE section LIKE ? LIMIT ?", (pattern, limit)
        )
