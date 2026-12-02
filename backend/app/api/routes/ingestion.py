"""API de ingesta y cola de trabajos."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import JSONResponse

from app.api.deps import get_container, require_admin
from app.core.container import ServiceContainer
from app.core.errors import ValidationError
from app.core.security import sanitize_filename

router = APIRouter(tags=["ingestion"])


@router.get("/ingestion/formats")
async def formats() -> dict[str, Any]:
    return {
        "supported": [
            {"format": "pdf", "mime": "application/pdf", "notes": "digital y escaneado (OCR)"},
            {"format": "epub", "mime": "application/epub+zip", "notes": "capítulos y metadatos"},
            {
                "format": "docx",
                "mime": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "notes": "títulos, párrafos y tablas",
            },
            {"format": "txt", "mime": "text/plain", "notes": "detección de codificación"},
            {"format": "md", "mime": "text/markdown", "notes": "encabezados, tablas y fórmulas"},
            {"format": "html", "mime": "text/html", "notes": "HTML local saneado"},
            {"format": "csv", "mime": "text/csv", "notes": "tablas con delimitador detectado"},
            {"format": "json", "mime": "application/json", "notes": "claves y valores aplanados"},
            {"format": "xml", "mime": "application/xml", "notes": "XML sin entidades ni DTD"},
            {
                "format": "xlsx",
                "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "notes": "hojas y valores almacenados (sin evaluar fórmulas)",
            },
            {
                "format": "pptx",
                "mime": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                "notes": "texto de diapositivas",
            },
        ],
        "max_size_mb": 200,
    }


@router.post("/ingestion/upload", dependencies=[Depends(require_admin)])
async def upload(
    request: Request,
    file: UploadFile = File(...),
    category: str | None = Form(None),
    container: ServiceContainer = Depends(get_container),
) -> JSONResponse:
    if not file.filename:
        raise ValidationError("El archivo no tiene nombre")
    if len(file.filename) > 255:
        raise ValidationError("Nombre de archivo demasiado largo")
    safe_name = sanitize_filename(file.filename)
    result = await container.ingestion.ingest_upload(
        file.file, safe_name, category=category
    )
    status_code = 200 if result["duplicate"] else 201
    payload = {
        "document": result["document"],
        "job": result["job"],
        "duplicate": result["duplicate"],
    }
    return JSONResponse(status_code=status_code, content=payload)


@router.get("/ingestion/jobs")
async def ingestion_jobs(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    status: str | None = None,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    items, total = container.jobs.list_jobs(status=status, page=page, page_size=page_size)
    for job in items:
        if job.get("doc_id"):
            doc = container.documents.find(job["doc_id"])
            job["document_title"] = doc["title"] if doc else None
            job["document_status"] = doc["status"] if doc else None
        job["stages"] = container.jobs.stages(job["id"])
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/ingestion/events")
async def ingestion_events(
    job_id: str | None = None,
    limit: int = Query(200, ge=1, le=1000),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    return {"items": container.jobs.events(job_id=job_id, limit=limit)}


@router.post("/ingestion/scan-inbox", dependencies=[Depends(require_admin)])
async def scan_inbox(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    result = await container.ingestion.scan_inbox()
    container.audit.log("inbox_scan", details=result)
    return result


@router.post("/ingestion/{doc_id}/reprocess", dependencies=[Depends(require_admin)])
async def reprocess(
    doc_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    return await container.ingestion.reprocess(doc_id)


@router.post("/ingestion/{doc_id}/cancel", dependencies=[Depends(require_admin)])
async def cancel_document(
    doc_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    return await container.ingestion.cancel(doc_id)


@router.get("/jobs")
async def list_jobs(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    status: str | None = None,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    items, total = container.jobs.list_jobs(status=status, page=page, page_size=page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/jobs/stats")
async def job_stats(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    return container.jobs.stats()


@router.get("/jobs/{job_id}")
async def get_job(
    job_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    job = container.jobs.get(job_id)
    job["stages"] = container.jobs.stages(job_id)
    if job.get("doc_id"):
        job["document"] = container.documents.find(job["doc_id"])
    job["events"] = container.jobs.events(job_id=job_id, limit=200)
    return job


@router.get("/jobs/{job_id}/stages")
async def job_stages(
    job_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    container.jobs.get(job_id)
    return {"items": container.jobs.stages(job_id)}


@router.post("/jobs/{job_id}/cancel", dependencies=[Depends(require_admin)])
async def cancel_job(
    job_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    job = container.jobs.request_cancel(job_id)
    return {"job": job, "cancel_requested": True}


@router.post("/jobs/{job_id}/retry", dependencies=[Depends(require_admin)])
async def retry_job(
    job_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    job = container.jobs.retry(job_id)
    if job.get("doc_id"):
        container.documents.update(job["doc_id"], status="QUEUED", error=None)
    return {"job": job, "queued": True}
