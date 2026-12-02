"""Endpoints de estado, recursos, modelos, logs y diagnósticos."""

from __future__ import annotations

import io
import json
import platform
import sys
import zipfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from app.api.deps import get_container, require_admin
from app.config import REPO_ROOT, Settings
from app.core.container import ServiceContainer
from app.core.logging import redact
from app.core.utils import utcnow

router = APIRouter(tags=["system"])


@router.get("/system/health")
async def health(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    return await container.health()


@router.get("/system/dashboard")
async def dashboard(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    documents = container.documents.stats()
    graph = container.graph.stats()
    jobs = container.jobs.stats()
    resources = container.resources.snapshot().as_dict()
    recent_docs = container.documents.list_documents(page=1, page_size=6)[0]
    activity = container.audit.recent(12)
    chunks_total = container.chunks.count()
    outbox = container.outbox.stats()
    ollama_available = (await container.llm.health()).available
    payload = {
        "documents": documents,
        "graph": graph,
        "jobs": jobs,
        "chunks": {
            "total": chunks_total,
            "by_type": container.chunks.count_by_type(),
        },
        "queries": container.chat.count_queries(),
        "conversations": len(container.chat.list_conversations(200)),
        "resources": resources,
        "engines": {
            "qdrant": container.vector.available,
            "ollama": ollama_available,
            "embeddings": container.embeddings.backend,
            "worker": bool(container.worker and container.worker.running),
        },
        "recent_documents": recent_docs,
        "activity": activity,
        "outbox": outbox,
    }
    container.history.maybe_record(
        {
            "documents": documents.get("total", 0),
            "documents_ready": documents.get("ready", 0),
            "chunks": chunks_total,
            "jobs_queued": jobs.get("queued", 0),
            "jobs_failed": jobs.get("failed", 0),
            "qdrant_available": container.vector.available,
            "ollama_available": ollama_available,
            "outbox_pending": outbox.get("pending_total", 0),
            "ram_available_mb": resources.get("ram_available_mb"),
            "ram_total_mb": resources.get("ram_total_mb"),
            "disk_free_gb": resources.get("disk_free_gb"),
            "load_1m": resources.get("load_1m"),
            "vram_mb": resources.get("vram_mb"),
        }
    )
    return payload


@router.get("/system/security")
async def security(
    request: Request, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    limiter = getattr(request.app.state, "rate_limiter", None)
    settings: Settings = container.settings
    return {
        "rate_limit": limiter.metrics() if limiter is not None else {},
        "sessions": container.sessions.stats(),
        "auth": {
            "token_configured": bool(settings.api_token),
            "session_ttl_minutes": settings.session_ttl_minutes,
            "cookie": "HttpOnly + SameSite=Strict + Secure(https)",
            "csrf": "X-CSRF-Token verificado en servidor",
        },
        "bind": {
            "host": settings.host,
            "loopback_only": settings.is_loopback,
            "public_bind_acknowledged": settings.allow_public_bind,
        },
        "parser_sandbox": {
            "enabled": settings.parser_sandbox_enabled,
            "timeout_seconds": settings.parser_timeout_seconds,
            "memory_limit_mb": settings.parser_memory_limit_mb,
            "cpu_limit_seconds": settings.parser_cpu_limit_seconds,
        },
    }


@router.get("/system/history")
async def history(
    limit: int = Query(100, ge=1, le=1000),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    return {
        "items": container.history.list(limit),
        "samples": container.history.count(),
        "retention": 5000,
        "interval_seconds": 30,
    }


@router.get("/system/info")
async def info(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    settings: Settings = container.settings
    return {
        "name": "AutoRAG-Forge 3.0",
        "version": "3.0.0",
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "repo_root": str(REPO_ROOT),
        "storage_dir": str(settings.storage_path),
        "bind": f"{settings.host}:{settings.port}",
        "loopback_only": settings.is_loopback,
        "offline_design": True,
        "docker": False,
        "telemetry": False,
        "features": {
            "ocr": settings.ocr_enabled,
            "vlm": settings.vlm_enabled,
            "worker": bool(container.worker and container.worker.running),
            "watcher": bool(container.watcher and container.watcher.running),
        },
        "versions": {
            "embeddings": container.embeddings.version,
            "collection": container.collection,
        },
    }


@router.get("/system/resources")
async def resources(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    snapshot = container.resources.snapshot()
    running = await container.llm.running_models()
    return {
        **snapshot.as_dict(),
        "backpressure": container.resources.backpressure_reason(),
        "running_models": [
            {
                "name": model.get("name"),
                "size_vram": model.get("size_vram"),
                "size": model.get("size"),
            }
            for model in running
        ],
    }


@router.get("/system/models")
async def models(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    health = await container.llm.health(force=True)
    configured = {
        "chat": container.settings_repo.get("chat_model") or container.settings.ollama_chat_model,
        "embedding": container.settings_repo.get("embed_model")
        or container.settings.ollama_embed_model,
        "vlm": container.settings_repo.get("vlm_model") or container.settings.ollama_vlm_model,
        "reranker": container.settings_repo.get("rerank_model")
        or container.settings.ollama_rerank_model,
    }
    return {
        "ollama": {
            "available": health.available,
            "base_url": health.base_url,
            "error": health.error,
        },
        "installed": [
            {
                "name": model.name,
                "size": model.size,
                "modified_at": model.modified_at,
                "parameters": model.details.get("parameter_size"),
                "quantization": model.details.get("quantization_level"),
            }
            for model in health.models
        ],
        "configured": configured,
        "active_embeddings": {
            "version": container.embeddings.version,
            "backend": container.embeddings.backend,
            "dim": container.embeddings.dim,
            "fallback": container.embeddings.is_fallback,
        },
        "registry": container.settings_repo.models(),
    }


@router.get("/system/logs")
async def logs(
    lines: int = Query(200, ge=1, le=2000),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    path = container.settings.logs_path / "app.log"
    if not path.exists():
        return {"lines": [], "path": str(path)}
    content = path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
    return {"lines": [redact(line)[:2000] for line in content], "path": str(path)}


@router.get("/system/integrity")
async def integrity(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    db_integrity = container.db.integrity_check()
    chunks = container.chunks.count()
    qdrant_count = container.vector.count(container.collection)
    outbox = container.outbox.stats()
    docs_missing_chunks = int(
        container.db.scalar(
            """
            SELECT COUNT(*) FROM documents d WHERE d.status='READY'
            AND NOT EXISTS (SELECT 1 FROM chunks c WHERE c.doc_id=d.id)
            """
        )
        or 0
    )
    fts_count = int(container.db.scalar("SELECT COUNT(*) FROM chunks_fts") or 0)
    return {
        "database": db_integrity,
        "chunks_sqlite": chunks,
        "chunks_fts": fts_count,
        "chunks_qdrant": qdrant_count,
        "documents_ready_without_chunks": docs_missing_chunks,
        "outbox": outbox,
        "consistent": (
            db_integrity == "ok"
            and fts_count == chunks
            and docs_missing_chunks == 0
            and outbox.get("pending_total", 0) == 0
        ),
        "timestamp": utcnow(),
    }


@router.post("/system/export-diagnostics", dependencies=[Depends(require_admin)])
async def export_diagnostics(
    container: ServiceContainer = Depends(get_container),
) -> Response:
    settings = container.settings
    health_data = await container.health()
    info_data = {
        "name": "AutoRAG-Forge 3.0",
        "version": "3.0.0",
        "python": sys.version.split()[0],
        "platform": platform.platform(),
    }
    config = {
        "host": settings.host,
        "port": settings.port,
        "storage": str(settings.storage_path),
        "concurrency": {
            "jobs": settings.max_concurrent_jobs,
            "llm": settings.max_concurrent_llm_calls,
            "batch": settings.max_embedding_batch_size,
        },
        "models": {
            "chat": settings.ollama_chat_model,
            "embed": settings.ollama_embed_model,
            "vlm": settings.ollama_vlm_model,
        },
        "api_token": "***" if settings.api_token else "",
    }
    log_path = settings.logs_path / "app.log"
    log_tail = ""
    if log_path.exists():
        log_tail = "\n".join(
            redact(line) for line in log_path.read_text(errors="replace").splitlines()[-500:]
        )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("health.json", json.dumps(health_data, indent=2, ensure_ascii=False))
        archive.writestr("info.json", json.dumps(info_data, indent=2, ensure_ascii=False))
        archive.writestr("config.json", json.dumps(config, indent=2, ensure_ascii=False))
        archive.writestr("integrity.json", json.dumps(await integrity(container), indent=2))
        archive.writestr(
            "history.json",
            json.dumps(container.history.list(200), indent=2, ensure_ascii=False),
        )
        archive.writestr(
            "security.json",
            json.dumps(
                {
                    "sessions": container.sessions.stats(),
                    "rate_limit": container.settings.rate_limit_per_minute,
                    "parser_sandbox": settings.parser_sandbox_enabled,
                    "auth_token_configured": bool(settings.api_token),
                    "loopback_only": settings.is_loopback,
                },
                indent=2,
            ),
        )
        archive.writestr("app.log", log_tail)
    container.audit.log("diagnostics_export")
    filename = f"autorag-diagnostics-{utcnow().replace(':', '')}.zip"
    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/system/paths")
async def paths(container: ServiceContainer = Depends(get_container)) -> dict[str, str]:
    settings = container.settings
    return {
        "storage": str(settings.storage_path),
        "library": str(settings.library_path),
        "assets": str(settings.assets_path),
        "qdrant": str(settings.qdrant_path),
        "backups": str(settings.backups_path),
        "logs": str(settings.logs_path),
        "inbox": str(settings.inbox_path),
        "database": str(settings.db_path),
    }


def _existing(path: Path) -> bool:
    return path.exists() and path.is_file()
