"""API de mantenimiento: integridad, reconciliación, reindexado y backups."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.api.deps import get_container, require_admin
from app.core.container import ServiceContainer
from app.core.errors import ValidationError
from app.core.utils import utcnow
from app.graph.builder import GraphService

logger = logging.getLogger(__name__)
router = APIRouter(tags=["maintenance"])


@router.get("/maintenance/integrity")
async def integrity(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    report = await container.indexing.reconcile()
    integrity_db = container.db.integrity_check()
    return {
        "database": integrity_db,
        **report,
        "timestamp": utcnow(),
    }


@router.post("/maintenance/reconcile", dependencies=[Depends(require_admin)])
async def reconcile(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    report = await container.indexing.reconcile()
    container.audit.log("reconcile", details=report)
    return report


class ReindexRequest(BaseModel):
    doc_id: str | None = Field(None, max_length=120)
    limit_documents: int = Field(20, ge=1, le=200)


@router.post("/maintenance/reindex", dependencies=[Depends(require_admin)])
async def reindex(
    body: ReindexRequest, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    documents = []
    if body.doc_id:
        documents = [container.documents.get(body.doc_id)]
    else:
        rows, _ = container.documents.list_documents(
            status="READY", page=1, page_size=body.limit_documents
        )
        documents = rows
    total_vectors = 0
    processed = 0
    for doc in documents:
        rows, _ = container.chunks.by_doc(doc["id"], page=1, page_size=100000)
        from app.pipeline.runner import _row_to_chunk

        chunks = [_row_to_chunk(row) for row in rows]
        result = await container.indexing.index_chunks(doc, chunks, replace=True)
        total_vectors += int(result.get("vectors", 0))
        processed += 1
    container.audit.log(
        "reindex", details={"documents": processed, "vectors": total_vectors}
    )
    return {
        "documents": processed,
        "vectors": total_vectors,
        "embedding_version": container.embeddings.version,
        "outbox": container.outbox.stats(),
    }


@router.post("/maintenance/rebuild-graph", dependencies=[Depends(require_admin)])
async def rebuild_graph(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    service = GraphService(container.graph)
    communities = service.rebuild_communities()
    master = container.summaries.rebuild_master_index()
    container.audit.log("graph_rebuild", details=communities)
    return {"communities": communities, "master_index": master}


class BackupRequest(BaseModel):
    verify: bool = True


@router.post("/maintenance/backup", dependencies=[Depends(require_admin)])
async def create_backup(
    request: BackupRequest | None = None, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    manifest = await container.backup.create_backup()
    if request is None or request.verify:
        manifest["verification"] = container.backup.verify_backup(manifest["backup_id"])
    return manifest


@router.get("/maintenance/backups")
async def list_backups(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    items = container.backup.list_backups()
    return {"items": items, "total": len(items)}


@router.get("/maintenance/backups/{backup_id}")
async def backup_detail(
    backup_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    manifest = container.backup.get_manifest(backup_id)
    manifest["verification"] = container.backup.verify_backup(backup_id)
    return manifest


class RestoreRequest(BaseModel):
    backup_id: str = Field(min_length=3, max_length=120)
    target_dir: str | None = Field(None, max_length=120)


@router.post("/maintenance/restore", dependencies=[Depends(require_admin)])
async def restore(
    body: RestoreRequest, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    if body.target_dir and ("/" in body.target_dir or ".." in body.target_dir):
        raise ValidationError("target_dir debe ser un nombre simple")
    return await container.backup.restore_backup(body.backup_id, body.target_dir)


@router.post("/maintenance/vacuum", dependencies=[Depends(require_admin)])
async def vacuum(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    before = container.settings.db_path.stat().st_size
    with container.db.connect() as conn:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.execute("VACUUM")
    after = container.settings.db_path.stat().st_size
    container.audit.log("vacuum", details={"before": before, "after": after})
    return {"before_bytes": before, "after_bytes": after}


@router.get("/maintenance/dlq")
async def dead_letters(
    limit: int = Query(50, ge=1, le=200),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    rows = container.db.query_all(
        "SELECT * FROM dead_letters ORDER BY created_at DESC LIMIT ?", (limit,)
    )
    return {"items": rows, "total": len(rows)}
