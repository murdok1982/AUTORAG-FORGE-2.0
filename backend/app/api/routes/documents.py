"""API de documentos: ficha, visor, assets, citas y dossier."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse, PlainTextResponse, Response
from pydantic import BaseModel

from app.api.deps import get_container, require_admin
from app.core.container import ServiceContainer
from app.core.errors import NotFoundError, ValidationError
from app.core.security import safe_join

logger = logging.getLogger(__name__)
router = APIRouter(tags=["documents"])

MEDIA_TYPES = {
    "pdf": "application/pdf",
    "epub": "application/epub+zip",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "html": "text/html; charset=utf-8",
    "csv": "text/csv; charset=utf-8",
    "json": "application/json",
    "xml": "application/xml",
    "txt": "text/plain; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
}


@router.get("/documents")
async def list_documents(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    status: str | None = None,
    format: str | None = None,
    q: str | None = Query(None, max_length=200),
    author: str | None = None,
    category: str | None = None,
    sort: str = "created_at_desc",
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    items, total = container.documents.list_documents(
        page=page,
        page_size=page_size,
        status=status,
        fmt=format,
        query=q,
        author=author,
        category=category,
        sort=sort,
    )
    for item in items:
        item["chunk_count"] = container.chunks.count(item["id"])
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/documents/{doc_id}")
async def get_document(
    doc_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    doc = container.documents.get(doc_id)
    chapters = container.db.query_all(
        "SELECT * FROM chapters WHERE doc_id=? ORDER BY idx", (doc_id,)
    )
    asset_rows = container.db.query_all(
        "SELECT id, sha256, path, page, kind, width, height, ocr_text, vision_description "
        "FROM document_assets WHERE doc_id=? ORDER BY page",
        (doc_id,),
    )
    entities = container.graph.entities_for_doc(doc_id)[:20]
    relations_total = int(
        container.db.scalar("SELECT COUNT(*) FROM relations WHERE doc_id=?", (doc_id,)) or 0
    )
    insights = container.analysis.list_insights(doc_id=doc_id, limit=10)
    summaries = container.db.query_all(
        "SELECT * FROM summaries WHERE doc_id=? ORDER BY kind, chapter_id", (doc_id,)
    )
    for summary in summaries:
        summary["sources"] = json.loads(summary.pop("sources_json") or "[]")
    glossary = container.db.query_all(
        "SELECT term, definition FROM glossary WHERE doc_id=? ORDER BY term LIMIT 50", (doc_id,)
    )
    chapters_by_id = {chapter["id"]: chapter for chapter in chapters}
    for summary in summaries:
        chapter = chapters_by_id.get(summary.get("chapter_id"))
        summary["chapter_title"] = chapter["title"] if chapter else None
    assets_base = f"/api/v1/documents/{doc_id}/assets"
    for asset in asset_rows:
        asset["url"] = f"{assets_base}/{asset['sha256']}"
    return {
        "document": doc,
        "chapters": chapters,
        "summaries": summaries,
        "glossary": glossary,
        "assets": asset_rows,
        "entities": entities,
        "insights": insights,
        "counts": {
            "chunks": container.chunks.count(doc_id),
            "entities": len(entities),
            "relations": relations_total,
            "insights": len(insights),
        },
    }


@router.get("/documents/{doc_id}/chunks")
async def list_chunks(
    doc_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    container.documents.get(doc_id)
    items, total = container.chunks.by_doc(doc_id, page=page, page_size=page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/documents/{doc_id}/content")
async def document_content(
    doc_id: str,
    page: int = Query(1, ge=1),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    doc = container.documents.get(doc_id)
    if page > max(1, doc["page_count"]):
        raise NotFoundError("Página fuera del documento")
    content = container.chunks.page_text(doc_id, page)
    return {
        "doc_id": doc_id,
        "title": doc["title"],
        "page": page,
        "total_pages": doc["page_count"],
        "content": content["content"],
        "chunks": content["chunks"],
    }


@router.get("/documents/{doc_id}/file")
async def document_file(
    doc_id: str, container: ServiceContainer = Depends(get_container)
) -> Response:
    doc = container.documents.get(doc_id)
    path = safe_join(container.settings.storage_path, doc["file_path"])
    if not path.is_file():
        raise NotFoundError("Archivo original no encontrado")
    media_type = MEDIA_TYPES.get(doc["format"], "application/octet-stream")
    if doc["format"] in {"pdf", "txt", "md"}:
        return FileResponse(
            path,
            media_type=media_type,
            headers={"Content-Disposition": f'inline; filename="{path.name}"'},
        )
    return FileResponse(
        path,
        media_type=media_type,
        filename=Path(doc["metadata"].get("original_name", path.name)).name,
    )


@router.get("/documents/{doc_id}/assets/{sha256}")
async def document_asset(
    doc_id: str, sha256: str, container: ServiceContainer = Depends(get_container)
) -> FileResponse:
    container.documents.get(doc_id)
    path = container.assets.resolve(doc_id, sha256)
    media = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
        ".svg": "image/svg+xml",
        ".tiff": "image/tiff",
        ".bmp": "image/bmp",
    }.get(path.suffix.lower(), "application/octet-stream")
    return FileResponse(
        path, media_type=media, headers={"Content-Disposition": "inline"}
    )


@router.get("/documents/{doc_id}/citations/{chunk_id}")
async def citation_context(
    doc_id: str, chunk_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    doc = container.documents.get(doc_id)
    chunk = container.chunks.get(chunk_id)
    if chunk["doc_id"] != doc_id:
        raise ValidationError("El chunk no pertenece al documento")
    page = chunk.get("page_start") or 1
    content = container.chunks.page_text(doc_id, page)
    surrounding, _ = container.chunks.by_doc(doc_id, page=1, page_size=500)
    index = next((i for i, item in enumerate(surrounding) if item["id"] == chunk_id), 0)
    return {
        "document": {"id": doc_id, "title": doc["title"], "format": doc["format"]},
        "chunk": chunk,
        "page": page,
        "page_content": content["content"],
        "surrounding_chunks": surrounding[max(0, index - 2) : index + 3],
    }


@router.get("/documents/{doc_id}/export")
async def export_dossier(
    doc_id: str, container: ServiceContainer = Depends(get_container)
) -> Response:
    detail = await get_document(doc_id, container)
    doc = detail["document"]
    lines = [
        f"# {doc['title']}",
        "",
        f"- **Autor:** {doc.get('author') or 'Desconocido'}",
        f"- **Idioma:** {doc.get('language') or 'No detectado'}",
        f"- **Formato:** {doc['format'].upper()}",
        f"- **Páginas:** {doc['page_count']}",
        f"- **Estado:** {doc['status']}",
        f"- **SHA-256:** {doc['sha256']}",
        "",
        "## Resumen ejecutivo",
        "",
        doc.get("summary") or "Sin resumen disponible.",
        "",
    ]
    chapter_summaries = [s for s in detail["summaries"] if s["kind"] == "chapter"]
    if chapter_summaries:
        lines.extend(["## Resúmenes por capítulo", ""])
        for summary in chapter_summaries:
            lines.extend(
                [f"### {summary.get('chapter_title') or 'Capítulo'}", "", summary["content"], ""]
            )
    if detail["entities"]:
        lines.extend(["## Entidades principales", ""])
        for entity in detail["entities"]:
            lines.append(
                f"- **{entity['name']}** ({entity['type']}, {entity['mention_count']} menciones)"
            )
        lines.append("")
    if detail["glossary"]:
        lines.extend(["## Glosario", ""])
        for term in detail["glossary"][:30]:
            lines.append(f"- **{term['term']}**: {term['definition']}")
        lines.append("")
    if detail["insights"]:
        lines.extend(["## Análisis cruzado", ""])
        for insight in detail["insights"]:
            lines.append(f"- **{insight['classification']}**: {insight['explanation']}")
            lines.append(f"  - A: {insight['claim_a'][:240]}")
            lines.append(f"  - B: {insight['claim_b'][:240]}")
        lines.append("")
    lines.extend(
        [
            "## Trazabilidad",
            "",
            "Las citas de este dossier proceden de chunks verificados con hash y páginas "
            "persistentes en la base de datos local.",
            "",
            f"Generado por AutoRAG-Forge 3.0 — {doc['updated_at']}",
        ]
    )
    markdown = "\n".join(lines)
    filename = "".join(
        ch if ch.isalnum() or ch in "-_ " else "_" for ch in doc["title"]
    )[:80]
    return Response(
        content=markdown,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename or "dossier"}.md"'},
    )


@router.delete("/documents/{doc_id}", dependencies=[Depends(require_admin)])
async def delete_document(
    doc_id: str,
    request: Request,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    doc = container.documents.get(doc_id)
    container.documents.delete(doc_id)
    await container.indexing.delete_document(doc_id)
    path = safe_join(container.settings.storage_path, doc["file_path"])
    try:
        path.unlink(missing_ok=True)
    except OSError:  # pragma: no cover
        logger.warning("No se pudo borrar el archivo inmutable")
    container.audit.log(
        "document_deleted",
        target=doc_id,
        details={"title": doc["title"], "sha256": doc["sha256"]},
        ip=request.client.host if request.client else None,
    )
    await container.events.publish("ingestion", {"kind": "deleted", "doc_id": doc_id})
    return {"deleted": True, "doc_id": doc_id}


class ReprocessRequest(BaseModel):
    pass


@router.get("/documents/{doc_id}/stats")
async def document_stats(
    doc_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    doc = container.documents.get(doc_id)
    chunks_by_type = container.db.query_all(
        "SELECT chunk_type, COUNT(*) AS n FROM chunks WHERE doc_id=? GROUP BY chunk_type",
        (doc_id,),
    )
    return {
        "doc_id": doc_id,
        "status": doc["status"],
        "pages": doc["page_count"],
        "chunks": {row["chunk_type"]: row["n"] for row in chunks_by_type},
        "entities": len(container.graph.entities_for_doc(doc_id)),
        "claims": len(container.graph.claims_for_doc(doc_id)),
        "insights": len(container.analysis.list_insights(doc_id=doc_id, limit=500)),
    }


__all__ = ["PlainTextResponse", "router"]
