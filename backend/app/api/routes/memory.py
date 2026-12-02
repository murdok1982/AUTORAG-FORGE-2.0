"""API de memoria de conocimiento (ENGINE 10)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.api.deps import get_container, require_admin
from app.core.container import ServiceContainer
from app.db.repositories.memory import record_feedback

router = APIRouter(tags=["memory"])


class RememberRequest(BaseModel):
    kind: str = Field(min_length=2, max_length=40)
    content: str = Field(min_length=1, max_length=4000)
    provenance: dict[str, Any]
    doc_id: str | None = None
    chunk_id: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    ttl_seconds: int | None = Field(default=None, ge=1, le=31_536_000)
    query: str | None = Field(default=None, max_length=4000)


class FeedbackRequest(BaseModel):
    question: str = Field(min_length=2, max_length=4000)
    doc_ids: list[str] = Field(default_factory=list, max_length=20)
    helpful: bool
    note: str | None = Field(default=None, max_length=1000)


@router.get("/memory")
async def list_memory(
    kind: str | None = Query(None, max_length=40),
    q: str | None = Query(None, max_length=200),
    limit: int = Query(50, ge=1, le=200),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    items = (
        container.memory.search(q, kind=kind, limit=limit)
        if q
        else container.memory.items(kind=kind, limit=limit)
    )
    return {"items": items, "stats": container.memory.stats()}


@router.get("/memory/{memory_id}")
async def memory_detail(
    memory_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    return {
        "memory": container.memory.get(memory_id),
        "events": container.memory.events(memory_id),
    }


@router.post("/memory", dependencies=[Depends(require_admin)])
async def remember(
    body: RememberRequest, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    memory = container.memory.remember(
        body.kind,
        body.content,
        provenance=body.provenance,
        doc_id=body.doc_id,
        chunk_id=body.chunk_id,
        confidence=body.confidence,
        ttl_seconds=body.ttl_seconds,
        query=body.query,
    )
    container.audit.log(
        "memory_created", target=memory["id"], details={"kind": memory["kind"]}
    )
    return {"memory": memory}


@router.delete("/memory/{memory_id}", dependencies=[Depends(require_admin)])
async def forget(
    memory_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    memory = container.memory.forget(memory_id)
    container.audit.log("memory_forgotten", target=memory_id)
    return {"memory": memory}


@router.post("/memory/expire", dependencies=[Depends(require_admin)])
async def expire(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    expired = container.memory.expire()
    container.audit.log("memory_expired", details={"count": expired})
    return {"expired": expired}


@router.post("/memory/feedback", dependencies=[Depends(require_admin)])
async def feedback(
    body: FeedbackRequest, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    memory = record_feedback(
        container.memory,
        question=body.question,
        doc_ids=body.doc_ids,
        helpful=body.helpful,
        note=body.note,
    )
    container.audit.log(
        "retrieval_feedback", target=memory["id"], details={"helpful": body.helpful}
    )
    return {"memory": memory}
