"""Construcción del grafo, comunidades, centralidad y consultas de subgrafo."""

from __future__ import annotations

import itertools
import logging
from collections import Counter
from typing import Any

import networkx as nx

from app.core.utils import new_id, utcnow
from app.db.repositories.graph import GraphRepository

logger = logging.getLogger(__name__)


class GraphService:
    def __init__(self, repository: GraphRepository) -> None:
        self.repository = repository

    def build(self, *, directed: bool = True) -> nx.DiGraph | nx.Graph:
        graph: nx.DiGraph | nx.Graph = nx.DiGraph() if directed else nx.Graph()
        for entity in self.repository.all_entities():
            graph.add_node(
                entity["id"],
                label=entity["name"],
                type=entity["type"],
                mention_count=entity["mention_count"],
                confidence=entity["confidence"],
            )
        for relation in self.repository.all_relations():
            if (
                relation["source_entity_id"] not in graph
                or relation["target_entity_id"] not in graph
            ):
                continue
            graph.add_edge(
                relation["source_entity_id"],
                relation["target_entity_id"],
                key=relation["id"],
                type=relation["relation_type"],
                confidence=relation["confidence"],
                doc_id=relation["doc_id"],
                evidence=relation["excerpt"],
            )
        return graph

    def rebuild_communities(self) -> dict[str, Any]:
        graph = self.build(directed=False)
        if graph.number_of_nodes() == 0:
            self.repository.replace_communities([], {})
            return {"communities": 0, "nodes": 0, "algorithm": "greedy_modularity"}
        if graph.number_of_nodes() > 5000:
            return {
                "communities": 0,
                "nodes": graph.number_of_nodes(),
                "skipped": True,
                "reason": "grafo demasiado grande para comunidades en un solo lote (límite 5000)",
            }
        communities: list[dict[str, Any]] = []
        members: dict[str, list[str]] = {}
        algorithm = "greedy_modularity"
        try:
            groups = nx.community.greedy_modularity_communities(
                graph, weight="weight", resolution=1.0
            )
        except Exception as exc:  # pragma: no cover
            logger.warning("Comunidades fallaron, usando componentes conexas: %s", exc)
            algorithm = "connected_components"
            groups = list(nx.connected_components(graph))
        for index, group in enumerate(groups):
            if not group:
                continue
            ranked = sorted(
                group,
                key=lambda node: graph.nodes[node].get("mention_count", 0),
                reverse=True,
            )
            label = str(graph.nodes[ranked[0]].get("label", ranked[0]))
            community_id = f"com_{index + 1}_{new_id('c')[-6:]}"
            communities.append(
                {
                    "id": community_id,
                    "level": 0,
                    "label": label[:120],
                    "summary": f"Comunidad de {len(group)} entidades conectadas",
                    "size": len(group),
                    "algorithm": algorithm,
                }
            )
            members[community_id] = [str(node) for node in ranked[:500]]
        self.repository.replace_communities(communities, members)
        return {
            "communities": len(communities),
            "nodes": graph.number_of_nodes(),
            "edges": graph.number_of_edges(),
            "algorithm": algorithm,
            "computed_at": utcnow(),
        }

    def centrality(self, limit: int = 20) -> list[dict[str, Any]]:
        graph = self.build(directed=False)
        if graph.number_of_nodes() == 0:
            return []
        if graph.number_of_nodes() <= 800:
            scores = nx.betweenness_centrality(graph, weight=None, normalized=True)
        else:
            scores = nx.degree_centrality(graph)
        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:limit]
        return [
            {
                "entity_id": node,
                "label": graph.nodes[node].get("label", node),
                "type": graph.nodes[node].get("type", "concept"),
                "score": round(score, 5),
            }
            for node, score in ranked
        ]

    def bridges(self, limit: int = 15) -> list[dict[str, Any]]:
        graph = self.build(directed=False)
        if graph.number_of_nodes() < 3:
            return []
        if graph.number_of_nodes() <= 500:
            scores = nx.betweenness_centrality(graph, normalized=True)
        else:
            scores = nx.degree_centrality(graph)
        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        result = []
        for node, score in ranked:
            degree = graph.degree(node)
            if degree < 2:
                continue
            result.append(
                {
                    "entity_id": node,
                    "label": graph.nodes[node].get("label", node),
                    "type": graph.nodes[node].get("type", "concept"),
                    "score": round(score, 5),
                    "degree": degree,
                }
            )
            if len(result) >= limit:
                break
        return result

    def graph_payload(
        self,
        *,
        entity_type: str | None = None,
        relation_type: str | None = None,
        community: str | None = None,
        query: str | None = None,
        as_of: str | None = None,
        limit: int = 300,
    ) -> dict[str, Any]:
        community_map: dict[str, str] = {}
        for row in self.repository.db.query_all(
            "SELECT community_id, entity_id FROM community_members"
        ):
            community_map[row["entity_id"]] = row["community_id"]
        entities, total = self.repository.list_entities(
            query=query, entity_type=entity_type, page=1, page_size=min(limit, 1000)
        )
        if community:
            entities = [
                entity
                for entity in entities
                if community_map.get(entity["id"]) == community
            ]
        allowed = {entity["id"] for entity in entities}
        relations = [
            relation
            for relation in self.repository.all_relations(as_of=as_of)
            if relation["source_entity_id"] in allowed
            and relation["target_entity_id"] in allowed
            and (relation_type is None or relation["relation_type"] == relation_type)
        ]
        degree: Counter[str] = Counter()
        for relation in relations:
            degree[relation["source_entity_id"]] += 1
            degree[relation["target_entity_id"]] += 1
        nodes = [
            {
                "id": entity["id"],
                "label": entity["name"],
                "type": entity["type"],
                "community": community_map.get(entity["id"]),
                "degree": degree.get(entity["id"], 0),
                "confidence": entity["confidence"],
                "mentions": entity["mention_count"],
            }
            for entity in entities
        ]
        edges = [
            {
                "id": relation["id"],
                "source": relation["source_entity_id"],
                "target": relation["target_entity_id"],
                "type": relation["relation_type"],
                "confidence": relation["confidence"],
                "doc_id": relation["doc_id"],
                "evidence": relation["excerpt"][:300],
            }
            for relation in relations
        ]
        return {
            "nodes": nodes,
            "edges": edges,
            "stats": {
                "nodes": len(nodes),
                "edges": len(edges),
                "total_entities": total,
                "entity_types": self.repository.entity_types(),
                "relation_types": self.repository.relation_types(),
            },
        }

    def subgraph(
        self, entity_id: str, depth: int = 1, *, as_of: str | None = None
    ) -> dict[str, Any]:
        depth = max(1, min(depth, 2))
        graph = self.build(directed=False)
        if entity_id not in graph:
            return {
                "nodes": [],
                "edges": [],
                "stats": {"nodes": 0, "edges": 0, "reason": "entidad_sin_aristas"},
            }
        neighborhood = nx.ego_graph(graph, entity_id, radius=depth)
        entity_lookup = {entity["id"]: entity for entity in self.repository.all_entities()}
        relations = [
            relation
            for relation in self.repository.all_relations(as_of=as_of)
            if relation["source_entity_id"] in neighborhood
            and relation["target_entity_id"] in neighborhood
        ]
        nodes = [
            {
                "id": node,
                "label": neighborhood.nodes[node].get("label", node),
                "type": neighborhood.nodes[node].get("type", "concept"),
                "degree": neighborhood.degree(node),
                "mentions": entity_lookup.get(node, {}).get("mention_count", 0),
            }
            for node in neighborhood.nodes
        ]
        edges = [
            {
                "id": relation["id"],
                "source": relation["source_entity_id"],
                "target": relation["target_entity_id"],
                "type": relation["relation_type"],
                "confidence": relation["confidence"],
                "doc_id": relation["doc_id"],
            }
            for relation in relations
        ]
        return {"nodes": nodes, "edges": edges, "stats": {"nodes": len(nodes), "edges": len(edges)}}

    def path(self, source: str, target: str) -> dict[str, Any]:
        graph = self.build(directed=False)
        if source not in graph or target not in graph:
            return {"path": [], "found": False}
        try:
            nodes = nx.shortest_path(graph, source, target)
        except nx.NetworkXNoPath:
            return {"path": [], "found": False}
        labels = [graph.nodes[node].get("label", node) for node in nodes]
        relations = []
        for left, right in itertools.pairwise(nodes):
            row = self.repository.db.query_one(
                "SELECT * FROM relations WHERE (source_entity_id=? AND target_entity_id=?) "
                "OR (source_entity_id=? AND target_entity_id=?) LIMIT 1",
                (left, right, right, left),
            )
            if row:
                relations.append(
                    {
                        "type": row["relation_type"],
                        "evidence": row["excerpt"][:300],
                        "doc_id": row["doc_id"],
                    }
                )
        return {"path": nodes, "labels": labels, "relations": relations, "found": True}
