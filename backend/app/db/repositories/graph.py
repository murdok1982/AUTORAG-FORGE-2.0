"""Persistencia del grafo de conocimiento con procedencia."""

from __future__ import annotations

import json
from typing import Any

from app.core.errors import NotFoundError, ValidationError
from app.core.utils import new_id, utcnow
from app.db.connection import Database


class GraphRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    # --- Entidades ---
    def create_entity(
        self,
        *,
        name: str,
        canonical_name: str,
        entity_type: str,
        description: str | None = None,
        confidence: float = 0.5,
    ) -> dict[str, Any]:
        entity_id = new_id("ent")
        now = utcnow()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO entities(id, name, canonical_name, type, description, confidence,
                    mention_count, created_at, updated_at)
                VALUES (?,?,?,?,?,?,0,?,?)
                """,
                (entity_id, name, canonical_name, entity_type, description, confidence, now, now),
            )
        return self.get_entity(entity_id)

    def find_entity_by_canonical(self, canonical_name: str) -> dict[str, Any] | None:
        row = self.db.query_one(
            "SELECT * FROM entities WHERE canonical_name = ? COLLATE NOCASE "
            "AND merged_into IS NULL",
            (canonical_name,),
        )
        return dict(row) if row else None

    def get_entity(self, entity_id: str) -> dict[str, Any]:
        row = self.db.query_one(
            "SELECT * FROM entities WHERE id = ? AND merged_into IS NULL", (entity_id,)
        )
        if not row:
            raise NotFoundError("Entidad no encontrada")
        aliases = self.db.query_all(
            "SELECT alias, source FROM entity_aliases WHERE entity_id = ? ORDER BY alias",
            (entity_id,),
        )
        entity = dict(row)
        entity["aliases"] = [a["alias"] for a in aliases]
        entity["mentions"] = self.mentions_for_entity(entity_id)
        entity["relations"] = self.relations_for_entity(entity_id)
        return entity

    def list_entities(
        self,
        *,
        query: str | None = None,
        entity_type: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[dict[str, Any]], int]:
        conditions: list[str] = []
        params: list[Any] = []
        conditions.append("e.merged_into IS NULL")
        if entity_type:
            conditions.append("e.type = ?")
            params.append(entity_type)
        if query:
            conditions.append(
                "(e.name LIKE ? OR e.canonical_name LIKE ? OR EXISTS "
                "(SELECT 1 FROM entity_aliases a WHERE a.entity_id=e.id AND a.alias LIKE ?))"
            )
            pattern = f"%{query}%"
            params.extend([pattern, pattern, pattern])
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        total = int(
            self.db.scalar(f"SELECT COUNT(*) FROM entities e {where}", tuple(params)) or 0
        )
        rows = self.db.query_all(
            f"""
            SELECT e.*, (SELECT COUNT(*) FROM relations r
                WHERE r.source_entity_id=e.id OR r.target_entity_id=e.id) AS degree
            FROM entities e {where}
            ORDER BY e.mention_count DESC, e.name COLLATE NOCASE ASC
            LIMIT ? OFFSET ?
            """,
            (*params, page_size, (page - 1) * page_size),
        )
        return [dict(row) for row in rows], total

    def add_alias(self, entity_id: str, alias: str, source: str = "extraction") -> None:
        if not alias.strip():
            return
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO entity_aliases(id, entity_id, alias, source) "
                "VALUES (?,?,?,?)",
                (new_id("als"), entity_id, alias.strip(), source),
            )

    def increment_mentions(self, entity_id: str, amount: int = 1) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE entities SET mention_count = mention_count + ?, updated_at=? WHERE id=?",
                (amount, utcnow(), entity_id),
            )

    def add_mention(
        self,
        *,
        entity_id: str,
        doc_id: str,
        chunk_id: str,
        page: int | None,
        excerpt: str,
        confidence: float,
        extractor_model: str,
    ) -> str:
        mention_id = new_id("mnt")
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO entity_mentions(id, entity_id, doc_id, chunk_id, page, excerpt,
                    confidence, extractor_model, extracted_at)
                VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (
                    mention_id,
                    entity_id,
                    doc_id,
                    chunk_id,
                    page,
                    excerpt[:1200],
                    confidence,
                    extractor_model,
                    utcnow(),
                ),
            )
        return mention_id

    def mentions_for_entity(self, entity_id: str) -> list[dict[str, Any]]:
        return self.db.query_all(
            """
            SELECT m.*, d.title AS doc_title FROM entity_mentions m
            JOIN documents d ON d.id = m.doc_id
            WHERE m.entity_id = ? ORDER BY m.extracted_at DESC LIMIT 50
            """,
            (entity_id,),
        )

    # --- Relaciones ---
    def add_relation(
        self,
        *,
        source_entity_id: str,
        target_entity_id: str,
        relation_type: str,
        doc_id: str,
        chunk_id: str,
        page: int | None,
        excerpt: str,
        confidence: float,
        extractor_model: str,
        description: str | None = None,
        valid_from: str | None = None,
        valid_to: str | None = None,
    ) -> bool:
        if source_entity_id == target_entity_id:
            return False
        _validate_window(valid_from, valid_to)
        with self.db.transaction() as conn:
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO relations(id, source_entity_id, target_entity_id,
                    relation_type, description, confidence, doc_id, chunk_id, page, excerpt,
                    extractor_model, extracted_at, valid_from, valid_to)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    new_id("rel"),
                    source_entity_id,
                    target_entity_id,
                    relation_type,
                    description,
                    confidence,
                    doc_id,
                    chunk_id,
                    page,
                    excerpt[:1200],
                    extractor_model,
                    utcnow(),
                    valid_from,
                    valid_to,
                ),
            )
            return cursor.rowcount > 0

    def relations_for_entity(
        self, entity_id: str, *, as_of: str | None = None
    ) -> list[dict[str, Any]]:
        temporal, params = _as_of_clause(as_of)
        return self.db.query_all(
            f"""
            SELECT r.*, s.name AS source_name, t.name AS target_name
            FROM relations r
            JOIN entities s ON s.id = r.source_entity_id
            JOIN entities t ON t.id = r.target_entity_id
            WHERE (r.source_entity_id = ? OR r.target_entity_id = ?){temporal}
            ORDER BY r.confidence DESC LIMIT 100
            """,
            (entity_id, entity_id, *params),
        )

    def list_relations(
        self,
        *,
        relation_type: str | None = None,
        doc_id: str | None = None,
        as_of: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        conditions: list[str] = []
        params: list[Any] = []
        if relation_type:
            conditions.append("r.relation_type = ?")
            params.append(relation_type)
        if doc_id:
            conditions.append("r.doc_id = ?")
            params.append(doc_id)
        if as_of:
            conditions.append(
                "COALESCE(r.valid_from, r.extracted_at) <= ? "
                "AND (r.valid_to IS NULL OR r.valid_to >= ?)"
            )
            params.extend([as_of, as_of])
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        total = int(self.db.scalar(f"SELECT COUNT(*) FROM relations r {where}", tuple(params)) or 0)
        rows = self.db.query_all(
            f"""
            SELECT r.*, s.name AS source_name, t.name AS target_name, d.title AS doc_title
            FROM relations r
            JOIN entities s ON s.id=r.source_entity_id
            JOIN entities t ON t.id=r.target_entity_id
            JOIN documents d ON d.id=r.doc_id
            {where} ORDER BY r.confidence DESC, r.id LIMIT ? OFFSET ?
            """,
            (*params, page_size, (page - 1) * page_size),
        )
        return rows, total

    # --- Claims ---
    def add_claim(
        self,
        *,
        doc_id: str,
        chunk_id: str,
        page: int | None,
        text: str,
        confidence: float,
        extractor_model: str,
        stance: str | None = None,
        subject_entity_id: str | None = None,
    ) -> str:
        claim_id = new_id("clm")
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO claims(id, doc_id, chunk_id, page, text, stance, confidence,
                    extractor_model, extracted_at, subject_entity_id)
                VALUES (?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    claim_id,
                    doc_id,
                    chunk_id,
                    page,
                    text[:4000],
                    stance,
                    confidence,
                    extractor_model,
                    utcnow(),
                    subject_entity_id,
                ),
            )
        return claim_id

    def claims_for_doc(self, doc_id: str, limit: int = 200) -> list[dict[str, Any]]:
        return self.db.query_all(
            "SELECT * FROM claims WHERE doc_id=? ORDER BY page, id LIMIT ?", (doc_id, limit)
        )

    def all_claims(self, limit: int = 1000) -> list[dict[str, Any]]:
        return self.db.query_all("SELECT * FROM claims ORDER BY doc_id, page LIMIT ?", (limit,))

    # --- Fusiones ---
    def record_merge(
        self,
        *,
        kept_entity_id: str,
        merged_entity_id: str,
        similarity: float,
        rationale: str,
    ) -> str:
        if kept_entity_id == merged_entity_id:
            raise ValueError("No se puede fusionar una entidad consigo misma")
        merge_id = new_id("mrg")
        mentions = [
            row["id"]
            for row in self.db.query_all(
                "SELECT id FROM entity_mentions WHERE entity_id=?", (merged_entity_id,)
            )
        ]
        relations = [row["id"] for row in self.db.query_all(
            "SELECT id FROM relations WHERE source_entity_id=? OR target_entity_id=?",
            (merged_entity_id, merged_entity_id),
        )]
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO entity_merges(id, kept_entity_id, merged_entity_id, similarity,
                    rationale, created_at, affected_mentions_json, affected_relations_json)
                VALUES (?,?,?,?,?,?,?,?)
                """,
                (
                    merge_id,
                    kept_entity_id,
                    merged_entity_id,
                    similarity,
                    rationale,
                    utcnow(),
                    json.dumps(mentions),
                    json.dumps(relations),
                ),
            )
            conn.execute(
                "UPDATE entity_mentions SET entity_id=? WHERE entity_id=?",
                (kept_entity_id, merged_entity_id),
            )
            conn.execute(
                "UPDATE relations SET source_entity_id=? WHERE source_entity_id=?",
                (kept_entity_id, merged_entity_id),
            )
            conn.execute(
                "UPDATE relations SET target_entity_id=? WHERE target_entity_id=?",
                (kept_entity_id, merged_entity_id),
            )
            conn.execute(
                "INSERT OR IGNORE INTO entity_aliases(id, entity_id, alias, source) "
                "SELECT ?, ?, name, 'merge' FROM entities WHERE id=?",
                (new_id("als"), kept_entity_id, merged_entity_id),
            )
            conn.execute(
                "UPDATE entities SET merged_into=?, updated_at=? WHERE id=?",
                (kept_entity_id, utcnow(), merged_entity_id),
            )
            conn.execute(
                "UPDATE entities SET mention_count = (SELECT COUNT(*) FROM entity_mentions m "
                "WHERE m.entity_id = entities.id) WHERE id IN (?,?)",
                (kept_entity_id, merged_entity_id),
            )
        return merge_id

    def revert_merge(self, merge_id: str) -> bool:
        row = self.db.query_one("SELECT * FROM entity_merges WHERE id=?", (merge_id,))
        if not row or row["reverted_at"]:
            return False
        mention_ids = json.loads(row["affected_mentions_json"] or "[]")
        relation_ids = json.loads(row["affected_relations_json"] or "[]")
        with self.db.transaction() as conn:
            for mention_id in mention_ids:
                conn.execute(
                    "UPDATE entity_mentions SET entity_id=? WHERE id=?",
                    (row["merged_entity_id"], mention_id),
                )
            for relation_id in relation_ids:
                conn.execute(
                    "UPDATE relations SET source_entity_id=? "
                    "WHERE id=? AND source_entity_id=?",
                    (row["merged_entity_id"], relation_id, row["kept_entity_id"]),
                )
                conn.execute(
                    "UPDATE relations SET target_entity_id=? "
                    "WHERE id=? AND target_entity_id=?",
                    (row["merged_entity_id"], relation_id, row["kept_entity_id"]),
                )
            conn.execute(
                "DELETE FROM entity_aliases WHERE entity_id=? AND source='merge'",
                (row["kept_entity_id"],),
            )
            conn.execute(
                "UPDATE entities SET merged_into=NULL, updated_at=? WHERE id=?",
                (utcnow(), row["merged_entity_id"]),
            )
            conn.execute(
                "UPDATE entity_merges SET reverted_at=? WHERE id=?", (utcnow(), merge_id)
            )
            conn.execute(
                "UPDATE entities SET mention_count = (SELECT COUNT(*) FROM entity_mentions m "
                "WHERE m.entity_id = entities.id) WHERE id IN (?,?)",
                (row["kept_entity_id"], row["merged_entity_id"]),
            )
        return True

    def list_merges(self) -> list[dict[str, Any]]:
        return self.db.query_all("SELECT * FROM entity_merges ORDER BY created_at DESC")

    # --- Comunidades ---
    def replace_communities(
        self, communities: list[dict[str, Any]], members: dict[str, list[str]]
    ) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM community_members")
            conn.execute("DELETE FROM communities")
            for community in communities:
                conn.execute(
                    """
                    INSERT INTO communities(id, level, label, summary, size, algorithm, computed_at)
                    VALUES (?,?,?,?,?,?,?)
                    """,
                    (
                        community["id"],
                        community.get("level", 0),
                        community["label"],
                        community.get("summary"),
                        community.get("size", 0),
                        community.get("algorithm", "greedy_modularity"),
                        utcnow(),
                    ),
                )
                for entity_id in members.get(community["id"], []):
                    conn.execute(
                        "INSERT OR IGNORE INTO community_members(community_id, entity_id) "
                        "VALUES (?,?)",
                        (community["id"], entity_id),
                    )

    def communities(self) -> list[dict[str, Any]]:
        rows = self.db.query_all("SELECT * FROM communities ORDER BY size DESC")
        for row in rows:
            row["members"] = self.db.query_all(
                """
                SELECT e.id, e.name, e.type, e.mention_count FROM community_members cm
                JOIN entities e ON e.id=cm.entity_id WHERE cm.community_id=?
                ORDER BY e.mention_count DESC LIMIT 30
                """,
                (row["id"],),
            )
        return rows

    # --- Estadísticas ---
    def stats(self) -> dict[str, Any]:
        return {
            "entities": int(self.db.scalar("SELECT COUNT(*) FROM entities") or 0),
            "relations": int(self.db.scalar("SELECT COUNT(*) FROM relations") or 0),
            "claims": int(self.db.scalar("SELECT COUNT(*) FROM claims") or 0),
            "communities": int(self.db.scalar("SELECT COUNT(*) FROM communities") or 0),
            "by_type": {
                row["type"]: row["n"]
                for row in self.db.query_all(
                    "SELECT type, COUNT(*) AS n FROM entities GROUP BY type ORDER BY n DESC"
                )
            },
            "by_relation": {
                row["relation_type"]: row["n"]
                for row in self.db.query_all(
                    "SELECT relation_type, COUNT(*) AS n FROM relations "
                    "GROUP BY relation_type ORDER BY n DESC"
                )
            },
        }

    def all_entities(self) -> list[dict[str, Any]]:
        return self.db.query_all("SELECT * FROM entities WHERE merged_into IS NULL")

    def all_relations(self, *, as_of: str | None = None) -> list[dict[str, Any]]:
        temporal, params = _as_of_clause(as_of, alias="r")
        return self.db.query_all(
            f"""
            SELECT r.*, s.name AS source_name, t.name AS target_name
            FROM relations r JOIN entities s ON s.id=r.source_entity_id
            JOIN entities t ON t.id=r.target_entity_id
            WHERE 1=1{temporal}
            """,
            tuple(params),
        )

    def set_relation_validity(
        self, relation_id: str, *, valid_from: str | None, valid_to: str | None
    ) -> dict[str, Any]:
        _validate_window(valid_from, valid_to)
        row = self.db.query_one("SELECT id FROM relations WHERE id=?", (relation_id,))
        if not row:
            raise NotFoundError("Relación no encontrada")
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE relations SET valid_from=?, valid_to=? WHERE id=?",
                (valid_from, valid_to, relation_id),
            )
        return self.db.query_one("SELECT * FROM relations WHERE id=?", (relation_id,)) or {}

    def set_claim_validity(
        self, claim_id: str, *, valid_from: str | None, valid_to: str | None
    ) -> dict[str, Any]:
        _validate_window(valid_from, valid_to)
        row = self.db.query_one("SELECT id FROM claims WHERE id=?", (claim_id,))
        if not row:
            raise NotFoundError("Afirmación no encontrada")
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE claims SET valid_from=?, valid_to=? WHERE id=?",
                (valid_from, valid_to, claim_id),
            )
        return self.db.query_one("SELECT * FROM claims WHERE id=?", (claim_id,)) or {}

    def entity_history(
        self, entity_id: str, *, limit: int = 100
    ) -> dict[str, Any]:
        """Cronología auditable de relaciones y afirmaciones de una entidad."""
        self.get_entity(entity_id)
        relations = self.db.query_all(
            """
            SELECT r.id, r.relation_type AS kind, r.extracted_at AS observed_at,
                   r.valid_from, r.valid_to, r.excerpt AS text, r.doc_id, r.chunk_id,
                   r.page, r.confidence, s.name AS source_name, t.name AS target_name
            FROM relations r
            JOIN entities s ON s.id=r.source_entity_id
            JOIN entities t ON t.id=r.target_entity_id
            WHERE r.source_entity_id=? OR r.target_entity_id=?
            """,
            (entity_id, entity_id),
        )
        claims = self.db.query_all(
            """
            SELECT c.id, 'claim' AS kind, c.extracted_at AS observed_at,
                   c.valid_from, c.valid_to, c.text, c.doc_id, c.chunk_id, c.page,
                   c.confidence, NULL AS source_name, NULL AS target_name
            FROM claims c WHERE c.subject_entity_id=?
            """,
            (entity_id,),
        )
        items = sorted(
            [*relations, *claims],
            key=lambda item: (item.get("observed_at") or "", item["id"]),
        )[:limit]
        return {
            "entity_id": entity_id,
            "items": items,
            "counts": {"relations": len(relations), "claims": len(claims)},
        }

    def entity_types(self) -> list[str]:
        return [
            row["type"]
            for row in self.db.query_all("SELECT DISTINCT type FROM entities ORDER BY type")
        ]

    def relation_types(self) -> list[str]:
        return [
            row["relation_type"]
            for row in self.db.query_all(
                "SELECT DISTINCT relation_type FROM relations ORDER BY relation_type"
            )
        ]


    def delete_for_doc(self, doc_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM relations WHERE doc_id=?", (doc_id,))
            conn.execute("DELETE FROM claims WHERE doc_id=?", (doc_id,))
            conn.execute("DELETE FROM entity_mentions WHERE doc_id=?", (doc_id,))
            conn.execute(
                "UPDATE entities SET mention_count = (SELECT COUNT(*) FROM entity_mentions m "
                "WHERE m.entity_id = entities.id)"
            )

    def recompute_mention_counts(self) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE entities SET mention_count = (SELECT COUNT(*) FROM entity_mentions m "
                "WHERE m.entity_id = entities.id)"
            )

    def entities_for_doc(self, doc_id: str) -> list[dict[str, Any]]:
        return self.db.query_all(
            """
            SELECT e.*, COUNT(m.id) AS doc_mentions FROM entities e
            JOIN entity_mentions m ON m.entity_id = e.id
            WHERE m.doc_id = ?
            GROUP BY e.id ORDER BY doc_mentions DESC, e.name ASC
            """,
            (doc_id,),
        )

    def bridge_entities(self, limit: int = 20) -> list[dict[str, Any]]:
        return self.db.query_all(
            """
            SELECT e.id, e.name, e.type, e.mention_count,
                   COUNT(DISTINCT r.doc_id) AS doc_count,
                   COUNT(r.id) AS relation_count
            FROM entities e JOIN relations r
              ON r.source_entity_id = e.id OR r.target_entity_id = e.id
            GROUP BY e.id
            HAVING doc_count > 1
            ORDER BY doc_count DESC, relation_count DESC LIMIT ?
            """,
            (limit,),
        )

    @staticmethod
    def decode_metadata(raw: str) -> dict[str, Any]:
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}


def _validate_window(valid_from: str | None, valid_to: str | None) -> None:
    if valid_from and valid_to and valid_from > valid_to:
        raise ValidationError(
            "Intervalo temporal inválido: valid_from no puede ser posterior a valid_to",
            details={"valid_from": valid_from, "valid_to": valid_to},
        )


def _as_of_clause(as_of: str | None, *, alias: str = "r") -> tuple[str, list[str]]:
    if not as_of:
        return "", []
    return (
        f" AND COALESCE({alias}.valid_from, {alias}.extracted_at) <= ?"
        f" AND ({alias}.valid_to IS NULL OR {alias}.valid_to >= ?)",
        [as_of, as_of],
    )
