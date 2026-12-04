from __future__ import annotations

from pathlib import Path

import pytest

from app.db.connection import Database
from app.db.migrate import migrate


def test_migrations_apply_and_are_idempotent(tmp_path: Path) -> None:
    db = Database(tmp_path / "app.db")
    applied = migrate(db)
    assert applied == [
        "001_init",
        "002_entity_merges",
        "003_admin_sessions",
        "004_metric_samples",
        "005_artifact_registry",
        "006_knowledge_memory",
        "007_eval_claims",
        "008_temporal_graph",
        "009_citation_integrity",
        "010_outbox_resilience",
        "011_chunk_generations",
    ]
    assert migrate(db) == []
    tables = {
        row["name"]
        for row in db.query_all("SELECT name FROM sqlite_master WHERE type='table'")
    }
    for expected in (
        "documents",
        "chunks",
        "chunks_fts",
        "jobs",
        "job_stages",
        "entities",
        "relations",
        "claims",
        "citations",
        "outbox",
        "evaluations",
        "audit_log",
    ):
        assert expected in tables
    assert db.integrity_check() == "ok"


def test_wal_mode_enabled(tmp_path: Path) -> None:
    db = Database(tmp_path / "app.db")
    migrate(db)
    assert db.scalar("PRAGMA journal_mode") == "wal"
    assert db.scalar("PRAGMA foreign_keys") == 1


def test_fts_triggers_sync(tmp_path: Path) -> None:
    db = Database(tmp_path / "app.db")
    migrate(db)
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO documents(id, sha256, title, format, file_path, file_size,
                status, created_at, updated_at)
            VALUES ('doc_1','sha','Título','txt','/tmp/x',10,'READY','now','now')
            """
        )
        conn.execute(
            """
            INSERT INTO chunks(id, doc_id, version, chunk_type, char_start, char_end,
                token_count, content_hash, parser_version, chunking_version, ordinal, content)
            VALUES ('chk_1','doc_1',1,'text',0,10,3,'h','p','c',0,'conocimiento local')
            """
        )
    assert db.scalar("SELECT COUNT(*) FROM chunks_fts") == 1
    with db.transaction() as conn:
        conn.execute("DELETE FROM chunks WHERE id='chk_1'")
    assert db.scalar("SELECT COUNT(*) FROM chunks_fts") == 0


def test_checksum_mismatch_detected(tmp_path: Path) -> None:
    db = Database(tmp_path / "app.db")
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    migration = migrations / "001_test.sql"
    migration.write_text("CREATE TABLE t(x INTEGER);", encoding="utf-8")
    assert migrate(db, migrations) == ["001_test"]
    migration.write_text("CREATE TABLE t(x INTEGER, y INTEGER);", encoding="utf-8")
    with pytest.raises(RuntimeError, match="cambió"):
        migrate(db, migrations)


def test_foreign_keys_cascade(tmp_path: Path) -> None:
    db = Database(tmp_path / "app.db")
    migrate(db)
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO documents(id, sha256, title, format, file_path, file_size,
                status, created_at, updated_at)
            VALUES ('doc_1','sha','T','txt','/tmp/x',10,'READY','now','now')
            """
        )
        conn.execute(
            """
            INSERT INTO chunks(id, doc_id, version, chunk_type, char_start, char_end,
                token_count, content_hash, parser_version, chunking_version, ordinal, content)
            VALUES ('chk_1','doc_1',1,'text',0,1,1,'h','p','c',0,'x')
            """
        )
    with db.transaction() as conn:
        conn.execute("DELETE FROM documents WHERE id='doc_1'")
    assert db.scalar("SELECT COUNT(*) FROM chunks") == 0
