"""Persistencia del conocimiento extraído con resolución y procedencia."""

from __future__ import annotations

import logging
from typing import Any

from app.config import Settings
from app.core.container import ServiceContainer
from app.db.repositories.graph import GraphRepository
from app.graph.extractor import ChunkExtraction, GraphExtractor
from app.graph.resolver import EntityResolver

logger = logging.getLogger(__name__)


class GraphIngestService:
    def __init__(self, container: ServiceContainer) -> None:
        self.container = container
        self.settings: Settings = container.settings
        self.repository: GraphRepository = container.graph
        self.llm = container.llm

    async def ingest_document(
        self, doc: dict[str, Any], chunks: list[dict[str, Any]]
    ) -> dict[str, Any]:
        self.repository.delete_for_doc(doc["id"])
        extractor = GraphExtractor(self.llm)
        extractions: list[ChunkExtraction] = await extractor.extract(chunks)
        resolver = EntityResolver(self.repository, threshold=self.settings.entity_merge_threshold)
        entity_count = 0
        relation_count = 0
        claim_count = 0
        models: set[str] = set()
        for extraction in extractions:
            chunk = next(
                (item for item in chunks if item["id"] == extraction.chunk_id), None
            )
            if chunk is None:
                continue
            chunk_id = chunk["id"]
            page = chunk.get("page_start")
            models.add(extraction.model)
            resolved_entities: dict[str, dict[str, Any]] = {}
            for entity in extraction.entities:
                resolved = resolver.resolve(
                    entity.name,
                    entity.type,
                    description=entity.description,
                    confidence=entity.confidence,
                )
                resolved_entities[entity.name.lower()] = resolved
                self.repository.add_mention(
                    entity_id=resolved["id"],
                    doc_id=doc["id"],
                    chunk_id=chunk_id,
                    page=page,
                    excerpt=entity.evidence or entity.name,
                    confidence=entity.confidence,
                    extractor_model=extraction.model,
                )
                self.repository.increment_mentions(resolved["id"], 1)
                entity_count += 1
            for relation in extraction.relations:
                source = resolved_entities.get(relation.source.lower())
                target = resolved_entities.get(relation.target.lower())
                if not source or not target:
                    source = source or resolver.resolve(relation.source, "concept")
                    target = target or resolver.resolve(relation.target, "concept")
                created = self.repository.add_relation(
                    source_entity_id=source["id"],
                    target_entity_id=target["id"],
                    relation_type=relation.relation_type,
                    doc_id=doc["id"],
                    chunk_id=chunk_id,
                    page=page,
                    excerpt=relation.evidence or relation.description or relation.relation_type,
                    confidence=relation.confidence,
                    extractor_model=extraction.model,
                    description=relation.description,
                )
                if created:
                    relation_count += 1
            for claim in extraction.claims:
                self.repository.add_claim(
                    doc_id=doc["id"],
                    chunk_id=chunk_id,
                    page=page,
                    text=claim.text,
                    confidence=claim.confidence,
                    extractor_model=extraction.model,
                    stance=claim.stance,
                )
                claim_count += 1
        self.repository.recompute_mention_counts()
        stats = {
            "entities": entity_count,
            "relations": relation_count,
            "claims": claim_count,
            "chunks_processed": len(extractions),
            "extractors": sorted(models),
        }
        logger.info(
            "Grafo extraído",
            extra={"extra_data": {"doc_id": doc["id"], **stats}},
        )
        return stats
