"""API del Model & Index Registry (ENGINE 12)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.api.deps import get_container, require_admin
from app.core.container import ServiceContainer

router = APIRouter(tags=["registry"])


class RegisterArtifactRequest(BaseModel):
    kind: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=1, max_length=200)
    version: str = Field(min_length=1, max_length=200)
    config: dict[str, Any] = Field(default_factory=dict)
    dependencies: list[str] = Field(default_factory=list)
    compatibility: dict[str, Any] = Field(default_factory=dict)
    status: str = "registered"
    provenance: str = Field(default="manual", max_length=80)


class ActivateArtifactRequest(BaseModel):
    artifact_id: str = Field(min_length=3, max_length=80)
    reason: str | None = Field(default=None, max_length=500)


@router.get("/registry")
async def list_artifacts(
    kind: str | None = Query(None, max_length=40),
    status: str | None = Query(None, max_length=20),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    return {
        "items": container.artifacts.items(kind=kind, status=status),
        "summary": container.artifacts.summary(),
    }


@router.get("/registry/{kind}/active")
async def active_artifact(
    kind: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    return {"kind": kind, "artifact": container.artifacts.active(kind)}


@router.get("/registry/{kind}/history")
async def artifact_history(
    kind: str,
    limit: int = Query(50, ge=1, le=200),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    return {"kind": kind, "items": container.artifacts.history(kind, limit=limit)}


@router.post("/registry", dependencies=[Depends(require_admin)])
async def register_artifact(
    body: RegisterArtifactRequest, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    artifact = container.artifacts.register(
        body.kind,
        body.name,
        body.version,
        config=body.config,
        dependencies=body.dependencies,
        compatibility=body.compatibility,
        status=body.status,
        provenance=body.provenance,
    )
    container.audit.log(
        "artifact_registered",
        target=artifact["id"],
        details={"kind": artifact["kind"], "version": artifact["version"]},
    )
    return {"artifact": artifact}


@router.post("/registry/{kind}/activate", dependencies=[Depends(require_admin)])
async def activate_artifact(
    kind: str,
    body: ActivateArtifactRequest,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    result = container.artifacts.activate(kind, body.artifact_id, reason=body.reason)
    container.audit.log(
        "artifact_activated",
        target=body.artifact_id,
        details={"kind": kind, "requires_reindex": result["requires_reindex"]},
    )
    return result
