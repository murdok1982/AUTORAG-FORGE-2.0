"""Dependencias de FastAPI: contenedor, sesión administrativa y CSRF."""

from __future__ import annotations

import secrets

from fastapi import Request

from app.config import Settings
from app.core.container import ServiceContainer
from app.core.errors import ForbiddenError, UnauthorizedError
from app.db.repositories.sessions import CSRF_HEADER, SESSION_COOKIE

MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
LOOPBACK_CLIENTS = frozenset({"127.0.0.1", "::1", "localhost", "testclient"})


def get_container(request: Request) -> ServiceContainer:
    container: ServiceContainer = request.app.state.container
    return container


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.container.settings
    return settings


def allowed_origins(settings: Settings) -> set[str]:
    origins = set(settings.cors_origins)
    port = settings.port
    origins.update(
        {
            f"http://127.0.0.1:{port}",
            f"http://localhost:{port}",
            f"http://[::1]:{port}",
        }
    )
    return origins


def origin_is_allowed(request: Request, settings: Settings) -> bool:
    """Sin Origin (curl/CLI) se permite; con Origin debe estar en la lista local."""
    origin = request.headers.get("origin")
    if not origin:
        return True
    return origin in allowed_origins(settings)


def require_admin(request: Request) -> None:
    """Protege acciones administrativas.

    Orden de aceptación:
      1. ``X-API-Token`` válido (clientes de línea de comandos; no CSRF-able);
      2. cookie de sesión HttpOnly válida + ``X-CSRF-Token`` en métodos mutantes;
      3. petición de loopback cuando no hay token configurado (modo local).
    """
    container: ServiceContainer = request.app.state.container
    settings = container.settings
    client_host = request.client.host if request.client else "unknown"
    mutating = request.method.upper() in MUTATING_METHODS
    if mutating and not origin_is_allowed(request, settings):
        raise ForbiddenError("Origen no permitido para operaciones mutantes")

    provided = request.headers.get("X-API-Token", "")
    if settings.api_token and provided:
        if secrets.compare_digest(provided, settings.api_token):
            return
        raise UnauthorizedError("Token administrativo inválido")

    cookie_token = request.cookies.get(SESSION_COOKIE, "")
    if cookie_token:
        session = container.sessions.find_valid(cookie_token)
        if session is not None:
            if mutating:
                csrf = request.headers.get(CSRF_HEADER, "")
                if not container.sessions.verify_csrf(session, csrf):
                    raise ForbiddenError("Token CSRF ausente o inválido")
            container.sessions.touch(str(session["id"]))
            request.state.admin_session = session
            return
        if settings.api_token:
            raise UnauthorizedError("Sesión caducada o revocada")

    if settings.api_token:
        raise UnauthorizedError("Token administrativo inválido o ausente")
    if client_host in LOOPBACK_CLIENTS:
        return
    raise UnauthorizedError("Acción administrativa solo permitida desde loopback")
