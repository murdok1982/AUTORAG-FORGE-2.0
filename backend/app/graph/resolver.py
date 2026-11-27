"""Resolución de entidades con alias, similitud y contexto (auditable)."""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Any

from app.db.repositories.graph import GraphRepository
from app.graph.extractor import normalize_name


def _tokens(name: str) -> set[str]:
    return {token for token in normalize_name(name).split() if len(token) > 2}


class EntityResolver:
    """Resuelve entidades evitando fusiones ciegas por umbral vectorial."""

    def __init__(self, repository: GraphRepository, *, threshold: float = 0.92) -> None:
        self.repository = repository
        self.threshold = threshold
        self._entities: list[dict[str, Any]] = repository.all_entities()
        self._aliases = {
            normalize_name(row["alias"]): row["entity_id"]
            for row in repository.db.query_all("SELECT entity_id, alias FROM entity_aliases")
        }
        self._by_canonical = {
            normalize_name(entity["canonical_name"]): entity for entity in self._entities
        }

    def resolve(
        self,
        name: str,
        entity_type: str,
        *,
        description: str | None = None,
        confidence: float = 0.5,
    ) -> dict[str, Any]:
        canonical = normalize_name(name)
        if not canonical:
            canonical = name.strip().lower()
        if canonical in self._by_canonical:
            entity = self._by_canonical[canonical]
            self.repository.add_alias(entity["id"], name)
            return entity
        if canonical in self._aliases:
            alias_entity: dict[str, Any] | None = None
            for candidate in self._entities:
                if candidate["id"] == self._aliases[canonical]:
                    alias_entity = candidate
                    break
            if alias_entity is not None:
                self.repository.add_alias(alias_entity["id"], name)
                return alias_entity
        match = self._fuzzy_match(name, entity_type)
        if match is not None:
            self.repository.add_alias(match["id"], name)
            if not match.get("description") and description:
                self.repository.db.execute(
                    "UPDATE entities SET description=? WHERE id=? AND description IS NULL",
                    (description[:500], match["id"]),
                )
            return match
        entity = self.repository.create_entity(
            name=name[:120],
            canonical_name=canonical[:120],
            entity_type=entity_type,
            description=(description or "")[:500] or None,
            confidence=confidence,
        )
        self._entities.append(entity)
        self._by_canonical[canonical] = entity
        self.repository.add_alias(entity["id"], name)
        return entity

    def _fuzzy_match(self, name: str, entity_type: str) -> dict[str, Any] | None:
        candidate_tokens = _tokens(name)
        if not candidate_tokens:
            return None
        best: tuple[float, dict[str, Any]] | None = None
        for entity in self._entities:
            if entity["type"] != entity_type and "concept" not in {entity["type"], entity_type}:
                continue
            existing_tokens = _tokens(entity["canonical_name"])
            if not existing_tokens:
                continue
            overlap = len(candidate_tokens & existing_tokens) / max(
                1, len(candidate_tokens | existing_tokens)
            )
            if overlap < 0.6 and not (
                normalize_name(name) in normalize_name(entity["canonical_name"])
                or normalize_name(entity["canonical_name"]) in normalize_name(name)
            ):
                continue
            ratio = SequenceMatcher(
                None, normalize_name(name), normalize_name(entity["canonical_name"])
            ).ratio()
            if ratio >= self.threshold and (best is None or ratio > best[0]):
                best = (ratio, entity)
        return best[1] if best else None
