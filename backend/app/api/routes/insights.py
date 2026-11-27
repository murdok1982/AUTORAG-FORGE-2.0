"""API de análisis cruzado, contradicciones e índice maestro."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.api.deps import get_container, require_admin
from app.core.container import ServiceContainer
from app.core.errors import ValidationError

router = APIRouter(tags=["insights"])


@router.get("/insights")
async def list_insights(
    kind: str | None = None,
    classification: str | None = None,
    doc_id: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    items = container.analysis.list_insights(
        kind=kind, classification=classification, doc_id=doc_id, limit=limit
    )
    return {"items": items, "total": len(items)}


@router.get("/insights/contradictions")
async def contradictions(
    limit: int = Query(100, ge=1, le=500),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    items = [
        insight
        for insight in container.analysis.list_insights(kind="cross_analysis", limit=500)
        if insight["classification"] in {"contradicción", "matización"}
    ][:limit]
    return {"items": items, "total": len(items)}


class AnalyzeRequest(BaseModel):
    doc_a: str = Field(min_length=3, max_length=120)
    doc_b: str = Field(min_length=3, max_length=120)


@router.post("/insights/analyze", dependencies=[Depends(require_admin)])
async def analyze_pair(
    body: AnalyzeRequest, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    if body.doc_a == body.doc_b:
        raise ValidationError("Se requieren dos documentos distintos")
    container.documents.get(body.doc_a)
    container.documents.get(body.doc_b)
    insights = await container.analysis.analyze_pair(body.doc_a, body.doc_b)
    container.audit.log(
        "cross_analysis",
        target=body.doc_a,
        details={"doc_b": body.doc_b, "insights": len(insights)},
    )
    return {"items": insights, "total": len(insights)}


@router.get("/master-index")
async def master_index(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    topics = container.db.query_all(
        """
        SELECT t.*, (SELECT COUNT(*) FROM document_topics dt WHERE dt.topic_id=t.id) AS docs,
               (SELECT GROUP_CONCAT(d.title, ' · ') FROM document_topics dt
                JOIN documents d ON d.id=dt.doc_id WHERE dt.topic_id=t.id LIMIT 5) AS sample_docs
        FROM master_topics t ORDER BY docs DESC, t.name ASC LIMIT 100
        """
    )
    tree = {topic["id"]: {**topic, "children": []} for topic in topics}
    roots = []
    for topic in tree.values():
        parent = topic.get("parent_id")
        if parent and parent in tree:
            tree[parent]["children"].append(topic)
        else:
            roots.append(topic)
    graph_service = container.graph
    bridges = graph_service.bridge_entities(20)
    contradictions = [
        insight
        for insight in container.analysis.list_insights(
            kind="cross_analysis", limit=300
        )
        if insight["classification"] == "contradicción"
    ][:25]
    authors = container.documents.authors()
    return {
        "taxonomy": roots,
        "topics_total": len(topics),
        "bridge_entities": bridges,
        "contradictions": contradictions,
        "authors": authors,
        "stats": graph_service.stats(),
        "documents": container.documents.stats(),
    }


@router.get("/master-index/topics/{topic_id}")
async def topic_detail(
    topic_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    topic = container.db.query_one("SELECT * FROM master_topics WHERE id=?", (topic_id,))
    if not topic:
        from app.core.errors import NotFoundError

        raise NotFoundError("Tema no encontrado")
    documents = container.db.query_all(
        """
        SELECT d.id, d.title, d.author, d.format, d.status, dt.weight
        FROM document_topics dt JOIN documents d ON d.id=dt.doc_id
        WHERE dt.topic_id=? ORDER BY dt.weight DESC LIMIT 100
        """,
        (topic_id,),
    )
    doc_ids = [doc["id"] for doc in documents]
    entities: list[dict[str, Any]] = []
    if doc_ids:
        placeholders = ",".join("?" for _ in doc_ids)
        entities = container.db.query_all(
            f"""
            SELECT e.id, e.name, e.type, COUNT(m.id) AS mentions
            FROM entities e JOIN entity_mentions m ON m.entity_id=e.id
            WHERE m.doc_id IN ({placeholders}) AND e.merged_into IS NULL
            GROUP BY e.id ORDER BY mentions DESC LIMIT 30
            """,
            tuple(doc_ids),
        )
    children = container.db.query_all(
        "SELECT * FROM master_topics WHERE parent_id=? ORDER BY name", (topic_id,)
    )
    return {"topic": topic, "documents": documents, "entities": entities, "children": children}
