"""Dependencias de FastAPI."""

from __future__ import annotations

import secrets

from fastapi import Request

from app.config import Settings
from app.core.container import ServiceContainer
from app.core.errors import UnauthorizedError


def get_container(request: Request) -> ServiceContainer:
    container: ServiceContainer = request.app.state.container
    return container


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.container.settings
    return settings


def require_admin(request: Request) -> None:
    """Protege acciones administrativas: token si existe, loopback si no."""
    container: ServiceContainer = request.app.state.container
    settings = container.settings
    client_host = request.client.host if request.client else "unknown"
    if settings.api_token:
        provided = request.headers.get("X-API-Token", "")
        if not provided or not secrets.compare_digest(provided, settings.api_token):
            raise UnauthorizedError("Token administrativo inválido o ausente")
        return
    if client_host in {"127.0.0.1", "::1", "testclient", "localhost"}:
        return
    raise UnauthorizedError("Acción administrativa solo permitida desde loopback")
