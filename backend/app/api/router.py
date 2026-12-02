"""Agregador de routers de la API v1."""

from __future__ import annotations

from fastapi import APIRouter

from app.api import ws
from app.api.routes import (
    chat,
    documents,
    evaluation,
    graph,
    ingestion,
    insights,
    maintenance,
    memory,
    registry,
    session,
    settings,
    system,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(system.router)
api_router.include_router(session.router)
api_router.include_router(settings.router)
api_router.include_router(documents.router)
api_router.include_router(ingestion.router)
api_router.include_router(graph.router)
api_router.include_router(insights.router)
api_router.include_router(chat.router)
api_router.include_router(evaluation.router)
api_router.include_router(maintenance.router)
api_router.include_router(registry.router)
api_router.include_router(memory.router)
api_router.include_router(ws.router)
