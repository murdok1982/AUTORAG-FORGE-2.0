"""Repositorio de documentos."""

from __future__ import annotations

import json
from typing import Any

from app.core.errors import NotFoundError
from app.core.utils import new_id, utcnow
from app.db.connection import Database

UPDATABLE = {
    "title",
    "author",
    "language",
    "format",
    "category",
    "published_at",
    "file_path",
    "file_size",
    "page_count",
    "status",
    "summary",
    "cover_path",
    "parser_version",
    "chunking_version",
    "chunk_generation",
    "embedding_version",
    "metadata_json",
    "error",
}


class DocumentRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def create(
        self,
        *,
        sha256: str,
        title: str,
        fmt: str,
        file_path: str,
        file_size: int,
        author: str | None = None,
        language: str | None = None,
        category: str | None = None,
        published_at: str | None = None,
        metadata: dict[str, Any] | None = None,
        status: str = "QUEUED",
    ) -> dict[str, Any]:
        doc_id = new_id("doc")
        now = utcnow()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO documents(
                    id, sha256, title, author, language, format, category, published_at,
                    file_path, file_size, status, metadata_json, created_at, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    doc_id,
                    sha256,
                    title,
                    author,
                    language,
                    fmt,
                    category,
                    published_at,
                    file_path,
                    file_size,
                    status,
                    json.dumps(metadata or {}, ensure_ascii=False),
                    now,
                    now,
                ),
            )
        return self.get(doc_id)

    def get(self, doc_id: str) -> dict[str, Any]:
        row = self.db.query_one("SELECT * FROM documents WHERE id = ?", (doc_id,))
        if not row:
            raise NotFoundError("Documento no encontrado")
        return self._decode(row)

    def find(self, doc_id: str) -> dict[str, Any] | None:
        row = self.db.query_one("SELECT * FROM documents WHERE id = ?", (doc_id,))
        return self._decode(row) if row else None

    def get_by_sha(self, sha256: str) -> dict[str, Any] | None:
        row = self.db.query_one("SELECT * FROM documents WHERE sha256 = ?", (sha256,))
        return self._decode(row) if row else None

    def update(self, doc_id: str, **fields: Any) -> dict[str, Any]:
        clean = {key: value for key, value in fields.items() if key in UPDATABLE}
        if not clean:
            return self.get(doc_id)
        if "metadata_json" in clean and isinstance(clean["metadata_json"], dict):
            clean["metadata_json"] = json.dumps(clean["metadata_json"], ensure_ascii=False)
        assignments = ", ".join(f"{key} = ?" for key in clean)
        params = [*clean.values(), utcnow(), doc_id]
        with self.db.transaction() as conn:
            cursor = conn.execute(
                f"UPDATE documents SET {assignments}, updated_at = ? WHERE id = ?", params
            )
            if cursor.rowcount == 0:
                raise NotFoundError("Documento no encontrado")
        return self.get(doc_id)

    def list_documents(
        self,
        *,
        page: int = 1,
        page_size: int = 25,
        status: str | None = None,
        fmt: str | None = None,
        query: str | None = None,
        author: str | None = None,
        category: str | None = None,
        sort: str = "created_at_desc",
    ) -> tuple[list[dict[str, Any]], int]:
        conditions: list[str] = []
        params: list[Any] = []
        if status:
            conditions.append("status = ?")
            params.append(status)
        if fmt:
            conditions.append("format = ?")
            params.append(fmt)
        if author:
            conditions.append("author = ?")
            params.append(author)
        if category:
            conditions.append("category = ?")
            params.append(category)
        if query:
            conditions.append("(title LIKE ? OR author LIKE ? OR summary LIKE ?)")
            pattern = f"%{query}%"
            params.extend([pattern, pattern, pattern])
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        order = {
            "created_at_asc": "created_at ASC",
            "title_asc": "title COLLATE NOCASE ASC",
            "pages_desc": "page_count DESC",
        }.get(sort, "created_at DESC")
        total = int(self.db.scalar(f"SELECT COUNT(*) FROM documents {where}", tuple(params)) or 0)
        offset = (page - 1) * page_size
        rows = self.db.query_all(
            f"SELECT * FROM documents {where} ORDER BY {order} LIMIT ? OFFSET ?",
            (*params, page_size, offset),
        )
        return [self._decode(row) for row in rows], total

    def delete(self, doc_id: str) -> dict[str, Any]:
        doc = self.get(doc_id)
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        return doc

    def set_status(self, doc_id: str, status: str, error: str | None = None) -> None:
        self.update(doc_id, status=status, error=error)

    def stats(self) -> dict[str, Any]:
        rows = self.db.query_all("SELECT status, COUNT(*) AS n FROM documents GROUP BY status")
        counts = {row["status"]: row["n"] for row in rows}
        total = sum(counts.values())
        formats = self.db.query_all(
            "SELECT format, COUNT(*) AS n FROM documents GROUP BY format ORDER BY n DESC"
        )
        return {
            "total": total,
            "by_status": counts,
            "by_format": {row["format"]: row["n"] for row in formats},
            "ready": counts.get("READY", 0),
            "pending": counts.get("QUEUED", 0) + counts.get("PROCESSING", 0),
            "errors": counts.get("ERROR", 0),
        }

    def authors(self) -> list[dict[str, Any]]:
        return self.db.query_all(
            """
            SELECT author, COUNT(*) AS n FROM documents
            WHERE author IS NOT NULL AND author != ''
            GROUP BY author ORDER BY n DESC, author ASC
            """
        )

    @staticmethod
    def _decode(row: dict[str, Any]) -> dict[str, Any]:
        if isinstance(row.get("metadata_json"), str):
            try:
                row["metadata"] = json.loads(row["metadata_json"])
            except json.JSONDecodeError:
                row["metadata"] = {}
        else:
            row["metadata"] = {}
        row.pop("metadata_json", None)
        return row
