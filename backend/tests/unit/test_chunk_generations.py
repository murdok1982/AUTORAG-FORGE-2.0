"""Generaciones de chunks: swap atómico, historial y rollback."""

from __future__ import annotations

import hashlib
from pathlib import Path

from app.db.connection import Database
from app.db.migrate import migrate
from app.db.repositories.chunks import ChunkRepository
from app.db.repositories.documents import DocumentRepository


def _chunk(doc_id: str, content: str, version: int) -> dict:
    return {
        "id": f"chk_{version}",
        "doc_id": doc_id,
        "version": version,
        "chapter_id": f"chap_{version}",
        "section": "Capítulo",
        "page_start": 1,
        "page_end": 1,
        "chunk_type": "text",
        "char_start": 0,
        "char_end": len(content),
        "token_count": len(content.split()),
        "content_hash": hashlib.sha256(content.encode()).hexdigest(),
        "parser_version": "p1",
        "chunking_version": "c1",
        "ordinal": 0,
        "content": content,
    }


def _chapter(doc_id: str, version: int) -> dict:
    return {
        "id": f"chap_{version}",
        "doc_id": doc_id,
        "idx": 0,
        "title": "Capítulo",
        "page_start": 1,
        "page_end": 1,
    }


def test_generation_swap_keeps_previous_generation(tmp_path: Path) -> None:
    db = Database(tmp_path / "app.db")
    migrate(db)
    documents = DocumentRepository(db)
    chunks = ChunkRepository(db)
    doc = documents.create(
        sha256="a" * 64,
        title="Documento",
        fmt="txt",
        file_path="storage/library/doc.txt",
        file_size=10,
    )
    chunks.replace_document(
        doc["id"], [_chunk(doc["id"], "contenido generación uno", 1)], [_chapter(doc["id"], 1)], 1
    )
    assert documents.get(doc["id"])["chunk_generation"] == 1
    assert chunks.by_doc(doc["id"])[0][0]["content"] == "contenido generación uno"
    assert db.scalar("SELECT COUNT(*) FROM chunk_history") == 0

    chunks.replace_document(
        doc["id"], [_chunk(doc["id"], "contenido generación dos", 2)], [_chapter(doc["id"], 2)], 2
    )
    assert documents.get(doc["id"])["chunk_generation"] == 2
    active = chunks.by_doc(doc["id"])[0]
    assert len(active) == 1
    assert active[0]["content"] == "contenido generación dos"
    history = db.query_all(
        "SELECT content, generation FROM chunk_history WHERE doc_id=?", (doc["id"],)
    )
    assert history == [{"content": "contenido generación uno", "generation": 1}]


def test_rollback_restores_generation_and_archives_current(tmp_path: Path) -> None:
    db = Database(tmp_path / "app.db")
    migrate(db)
    documents = DocumentRepository(db)
    chunks = ChunkRepository(db)
    doc = documents.create(
        sha256="b" * 64,
        title="Documento",
        fmt="txt",
        file_path="storage/library/doc.txt",
        file_size=10,
    )
    for generation, content in ((1, "uno"), (2, "dos")):
        chunks.replace_document(
            doc["id"],
            [_chunk(doc["id"], content, generation)],
            [_chapter(doc["id"], generation)],
            generation,
        )
    restored = chunks.rollback_generation(doc["id"], 1)
    assert restored == 1
    assert documents.get(doc["id"])["chunk_generation"] == 1
    assert chunks.by_doc(doc["id"])[0][0]["content"] == "uno"
    archived = {
        row["generation"]
        for row in db.query_all(
            "SELECT generation FROM chunk_history WHERE doc_id=?", (doc["id"],)
        )
    }
    assert 2 in archived


def test_prune_history_keeps_requested_generations(tmp_path: Path) -> None:
    db = Database(tmp_path / "app.db")
    migrate(db)
    documents = DocumentRepository(db)
    chunks = ChunkRepository(db)
    doc = documents.create(
        sha256="c" * 64,
        title="Documento",
        fmt="txt",
        file_path="storage/library/doc.txt",
        file_size=10,
    )
    for generation in (1, 2, 3):
        chunks.replace_document(
            doc["id"],
            [_chunk(doc["id"], f"contenido {generation}", generation)],
            [_chapter(doc["id"], generation)],
            generation,
        )
    chunks.prune_history(doc["id"], keep_generations=1)
    generations = {
        row["generation"]
        for row in db.query_all(
            "SELECT generation FROM chunk_history WHERE doc_id=?", (doc["id"],)
        )
    }
    assert generations == {2}
