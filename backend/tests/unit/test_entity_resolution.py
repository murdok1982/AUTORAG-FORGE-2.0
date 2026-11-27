from __future__ import annotations

import pytest

from app.graph.resolver import EntityResolver


def _seed_doc(container) -> tuple[str, str]:
    doc = container.documents.create(
        sha256="sha_ent",
        title="Entidades",
        fmt="txt",
        file_path="library/sha_ent.txt",
        file_size=10,
    )
    container.documents.update(doc["id"], status="READY")
    with container.db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO chunks(id, doc_id, version, chunk_type, char_start, char_end,
                token_count, content_hash, parser_version, chunking_version, ordinal, content)
            VALUES ('chk_ent',?,1,'text',0,10,2,'h','p','c',0,'texto de prueba')
            """,
            (doc["id"],),
        )
    return doc["id"], "chk_ent"


def test_exact_and_alias_resolution(container) -> None:
    resolver = EntityResolver(container.graph)
    first = resolver.resolve("GraphRAG", "concept")
    second = resolver.resolve("graphrag", "concept")
    assert first["id"] == second["id"]
    container.graph.add_alias(first["id"], "G-RAG")
    fresh = EntityResolver(container.graph)
    aliased = fresh.resolve("G-RAG", "concept")
    assert aliased["id"] == first["id"]


def test_fuzzy_merge_requires_same_type_and_context(container) -> None:
    resolver = EntityResolver(container.graph)
    base = resolver.resolve("Knowledge Graph", "concept")
    merged = resolver.resolve("Knowledge Graphs", "concept")
    assert merged["id"] == base["id"]
    organization = resolver.resolve("Knowledge Graphs", "organization")
    assert organization["id"] != base["id"]


def test_ambiguous_names_are_not_merged_blindly(container) -> None:
    resolver = EntityResolver(container.graph)
    first = resolver.resolve("Modelo A", "concept")
    second = resolver.resolve("Modelo B", "concept")
    assert first["id"] != second["id"]


def test_merge_and_revert_restores_provenance(container) -> None:
    doc_id, chunk_id = _seed_doc(container)
    kept = container.graph.create_entity(
        name="GraphRAG", canonical_name="graphrag", entity_type="concept"
    )
    merged = container.graph.create_entity(
        name="Graph RAG", canonical_name="graph rag", entity_type="concept"
    )
    container.graph.add_mention(
        entity_id=merged["id"],
        doc_id=doc_id,
        chunk_id=chunk_id,
        page=1,
        excerpt="Graph RAG aparece aquí",
        confidence=0.8,
        extractor_model="test",
    )
    container.graph.recompute_mention_counts()
    merge_id = container.graph.record_merge(
        kept_entity_id=kept["id"],
        merged_entity_id=merged["id"],
        similarity=0.95,
        rationale="misma entidad verificada",
    )
    mentions = container.db.query_all(
        "SELECT * FROM entity_mentions WHERE chunk_id=?", (chunk_id,)
    )
    assert mentions[0]["entity_id"] == kept["id"]
    hidden = [
        entity
        for entity in container.graph.list_entities(page_size=100)[0]
        if entity["id"] == merged["id"]
    ]
    assert hidden == []
    assert container.graph.revert_merge(merge_id) is True
    restored = container.db.query_all(
        "SELECT * FROM entity_mentions WHERE chunk_id=?", (chunk_id,)
    )
    assert restored[0]["entity_id"] == merged["id"]
    assert container.graph.revert_merge(merge_id) is False
    merges = container.graph.list_merges()
    assert merges[0]["reverted_at"]


def test_merge_requires_distinct_entities(container) -> None:
    entity = container.graph.create_entity(
        name="X", canonical_name="x", entity_type="concept"
    )
    with pytest.raises(ValueError):
        container.graph.record_merge(
            kept_entity_id=entity["id"],
            merged_entity_id=entity["id"],
            similarity=1.0,
            rationale="inválida",
        )
