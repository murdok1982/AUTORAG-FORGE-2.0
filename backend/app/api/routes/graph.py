"""API del grafo de conocimiento, entidades y relaciones."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from app.api.deps import get_container, require_admin
from app.core.container import ServiceContainer
from app.core.errors import NotFoundError, ValidationError
from app.graph.builder import GraphService

router = APIRouter(tags=["graph"])


def _graph_service(container: ServiceContainer) -> GraphService:
    return GraphService(container.graph)


@router.get("/graph")
async def graph(
    entity_type: str | None = None,
    relation_type: str | None = None,
    community: str | None = None,
    q: str | None = Query(None, max_length=120),
    as_of: str | None = Query(None, max_length=40),
    limit: int = Query(300, ge=10, le=1000),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    payload = _graph_service(container).graph_payload(
        entity_type=entity_type,
        relation_type=relation_type,
        community=community,
        query=q,
        as_of=as_of,
        limit=limit,
    )
    payload["communities"] = container.graph.communities()
    return payload


@router.get("/graph/subgraph")
async def subgraph(
    entity_id: str,
    depth: int = Query(1, ge=1, le=2),
    as_of: str | None = Query(None, max_length=40),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    return _graph_service(container).subgraph(entity_id, depth, as_of=as_of)


@router.get("/graph/communities")
async def communities(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    return {"items": container.graph.communities()}


@router.post("/graph/communities/rebuild", dependencies=[Depends(require_admin)])
async def rebuild_communities(
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    result = _graph_service(container).rebuild_communities()
    container.audit.log("communities_rebuild", details=result)
    return result


@router.get("/graph/path")
async def path(
    source: str, target: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    return _graph_service(container).path(source, target)


@router.get("/graph/centrality")
async def centrality(
    limit: int = Query(20, ge=1, le=100),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    service = _graph_service(container)
    return {"centrality": service.centrality(limit), "bridges": service.bridges(15)}


@router.get("/entities")
async def list_entities(
    q: str | None = Query(None, max_length=120),
    type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    items, total = container.graph.list_entities(
        query=q, entity_type=type, page=page, page_size=page_size
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/entities/{entity_id}")
async def get_entity(
    entity_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    entity = container.graph.get_entity(entity_id)
    entity["communities"] = container.db.query_all(
        "SELECT c.id, c.label, c.size FROM communities c JOIN community_members cm "
        "ON cm.community_id=c.id WHERE cm.entity_id=?",
        (entity_id,),
    )
    entity["documents"] = container.db.query_all(
        """
        SELECT DISTINCT d.id, d.title FROM entity_mentions m
        JOIN documents d ON d.id=m.doc_id WHERE m.entity_id=? LIMIT 50
        """,
        (entity_id,),
    )
    return entity


class MergeRequest(BaseModel):
    target_id: str = Field(min_length=3, max_length=120)
    similarity: float = Field(0.95, ge=0.0, le=1.0)
    rationale: str = Field("Fusión manual verificada por el operador", max_length=500)


@router.post("/entities/{entity_id}/merge", dependencies=[Depends(require_admin)])
async def merge_entity(
    entity_id: str,
    body: MergeRequest,
    request: Request,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    kept = container.graph.get_entity(entity_id)
    target = container.graph.get_entity(body.target_id)
    if kept["id"] == target["id"]:
        raise ValidationError("No se puede fusionar una entidad consigo misma")
    merge_id = container.graph.record_merge(
        kept_entity_id=kept["id"],
        merged_entity_id=target["id"],
        similarity=body.similarity,
        rationale=body.rationale,
    )
    container.audit.log(
        "entity_merge",
        target=entity_id,
        details={"merged": target["id"], "merge_id": merge_id},
        ip=request.client.host if request.client else None,
    )
    return {"merge_id": merge_id, "kept": kept["id"], "merged": target["id"]}


@router.get("/entities/merges")
async def list_merges(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    return {"items": container.graph.list_merges()}


@router.post("/entities/merges/{merge_id}/revert", dependencies=[Depends(require_admin)])
async def revert_merge(
    merge_id: str,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    reverted = container.graph.revert_merge(merge_id)
    if not reverted:
        raise NotFoundError("Fusión no encontrada o ya revertida")
    container.audit.log("entity_merge_revert", target=merge_id)
    return {"merge_id": merge_id, "reverted": True}


class ValidityPayload(BaseModel):
    valid_from: str | None = Field(default=None, max_length=40)
    valid_to: str | None = Field(default=None, max_length=40)


@router.patch("/relations/{relation_id}/validity", dependencies=[Depends(require_admin)])
async def set_relation_validity(
    relation_id: str,
    body: ValidityPayload,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    relation = container.graph.set_relation_validity(
        relation_id, valid_from=body.valid_from, valid_to=body.valid_to
    )
    container.audit.log("relation_validity_updated", target=relation_id)
    return {"relation": relation}


@router.patch("/claims/{claim_id}/validity", dependencies=[Depends(require_admin)])
async def set_claim_validity(
    claim_id: str,
    body: ValidityPayload,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    claim = container.graph.set_claim_validity(
        claim_id, valid_from=body.valid_from, valid_to=body.valid_to
    )
    container.audit.log("claim_validity_updated", target=claim_id)
    return {"claim": claim}


@router.get("/entities/{entity_id}/history")
async def entity_history(
    entity_id: str,
    limit: int = Query(100, ge=1, le=500),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    return container.graph.entity_history(entity_id, limit=limit)


@router.get("/relations")
async def list_relations(
    type: str | None = None,
    doc_id: str | None = None,
    as_of: str | None = Query(None, max_length=40),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    items, total = container.graph.list_relations(
        relation_type=type, doc_id=doc_id, as_of=as_of, page=page, page_size=page_size
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}
