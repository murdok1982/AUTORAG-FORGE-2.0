"""Agregador de routers de la API v1."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import settings, system

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(system.router)
api_router.include_router(settings.router)
