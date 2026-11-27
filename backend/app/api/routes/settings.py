"""Configuración runtime y selección validada de modelos."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator

from app.api.deps import get_container, require_admin
from app.core.container import ServiceContainer
from app.core.errors import ValidationError
from app.core.utils import utcnow

router = APIRouter(tags=["settings"])

PROFILES = {"ECO", "BALANCED", "PERFORMANCE", "MANUAL"}


class SettingsPatch(BaseModel):
    chat_model: str | None = None
    embed_model: str | None = None
    vlm_model: str | None = None
    rerank_model: str | None = None
    vlm_enabled: Literal["auto", "true", "false"] | None = None
    ocr_enabled: bool | None = None
    resource_profile: Literal["ECO", "BALANCED", "PERFORMANCE", "MANUAL"] | None = None
    rag_top_k: int | None = Field(None, ge=1, le=50)
    crosslink_threshold: float | None = Field(None, ge=0.0, le=1.0)

    @field_validator("chat_model", "embed_model", "vlm_model", "rerank_model")
    @classmethod
    def _model_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        cleaned = value.strip()
        if not cleaned or len(cleaned) > 200:
            raise ValueError("Nombre de modelo inválido")
        return cleaned


@router.get("/settings")
async def get_settings(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    settings = container.settings
    values = container.settings_repo.all()
    return {
        "runtime": values,
        "effective": {
            "chat_model": values.get("chat_model") or settings.ollama_chat_model,
            "embed_model": values.get("embed_model") or settings.ollama_embed_model,
            "vlm_model": values.get("vlm_model") or settings.ollama_vlm_model,
            "rerank_model": values.get("rerank_model") or settings.ollama_rerank_model,
            "vlm_enabled": values.get("vlm_enabled", settings.vlm_enabled),
            "ocr_enabled": values.get("ocr_enabled", settings.ocr_enabled),
            "resource_profile": container.resources.limits.profile,
            "rag_top_k": int(values.get("rag_top_k", settings.rag_top_k)),
            "crosslink_threshold": float(
                values.get("crosslink_threshold", settings.crosslink_threshold)
            ),
        },
        "limits": {
            "max_concurrent_jobs": settings.max_concurrent_jobs,
            "max_concurrent_llm_calls": settings.max_concurrent_llm_calls,
            "max_embedding_batch_size": settings.max_embedding_batch_size,
            "job_lease_seconds": settings.job_lease_seconds,
            "job_retry_limit": settings.job_retry_limit,
        },
        "profiles": sorted(PROFILES),
        "updated_at": utcnow(),
    }


@router.patch("/settings", dependencies=[Depends(require_admin)])
async def patch_settings(
    patch: SettingsPatch,
    request: Request,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    changes = patch.model_dump(exclude_none=True)
    if not changes:
        raise ValidationError("No se enviaron cambios")
    health = await container.llm.health(force=True)
    installed = {model.name for model in health.models}
    installed_roots = {name.split(":")[0] for name in installed}
    for role in ("chat_model", "embed_model", "vlm_model", "rerank_model"):
        if role in changes:
            model = changes[role]
            if (
                health.available
                and model not in installed
                and model.split(":")[0] not in installed_roots
            ):
                raise ValidationError(
                    f"El modelo '{model}' no está instalado en Ollama",
                    details={"role": role, "installed": sorted(installed)[:50]},
                )
            if not health.available:
                raise ValidationError(
                    "Ollama no está disponible: no se puede cambiar de modelo",
                    details={"installed": []},
                )
    if "resource_profile" in changes:
        container.resources.apply_profile(changes["resource_profile"])
        changes["resource_profile"] = container.resources.limits.profile
    if "rag_top_k" in changes:
        container.settings.rag_top_k = int(changes["rag_top_k"])
    if "crosslink_threshold" in changes:
        container.settings.crosslink_threshold = float(changes["crosslink_threshold"])
    if "vlm_enabled" in changes:
        container.settings.vlm_enabled = changes["vlm_enabled"]

    for key, value in changes.items():
        container.settings_repo.set(key, value)
    container.audit.log(
        "settings_patch",
        details={"keys": sorted(changes)},
        ip=request.client.host if request.client else None,
    )
    if "embed_model" in changes:
        # Requiere reindexado explícito; no se cambia el índice en silencio.
        return {
            "applied": changes,
            "reindex_required": True,
            "message": "Modelo de embeddings actualizado en configuración. "
            "Ejecuta maintenance/reindex para reconstruir el índice.",
        }
    return {"applied": changes, "reindex_required": False}


@router.post("/settings/models/refresh", dependencies=[Depends(require_admin)])
async def refresh_models(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    health = await container.llm.health(force=True)
    await container._refresh_model_registry()
    return {
        "ollama_available": health.available,
        "models": [model.name for model in health.models],
        "error": health.error,
    }


@router.post("/settings/embeddings/reload", dependencies=[Depends(require_admin)])
async def reload_embeddings(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    previous = container.embeddings.version
    version = await container.embeddings.refresh()
    if container.vector.available:
        container.vector.ensure_collection(container.collection, container.embeddings.dim)
    container.index_versions.ensure(
        kind="chunks",
        version=version,
        collection=container.collection,
        dim=container.embeddings.dim,
        model=version,
    )
    return {
        "previous": previous,
        "current": version,
        "backend": container.embeddings.backend,
        "fallback": container.embeddings.is_fallback,
        "dim": container.embeddings.dim,
        "reindex_required": previous != version,
    }
