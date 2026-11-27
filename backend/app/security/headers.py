"""Middleware de cabeceras de seguridad y validación de Host."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.errors import error_body

ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1", "testserver"}

CSP_API = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
CSP_FRONTEND = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self' "
    "http://127.0.0.1:8000 http://localhost:8000; frame-ancestors 'none'; "
    "base-uri 'self'; form-action 'self'; object-src 'none'"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        path = request.url.path
        if path.startswith("/api/"):
            response.headers["Content-Security-Policy"] = CSP_API
            if path != "/api/v1/openapi.json":
                response.headers["Cache-Control"] = "no-store"
        elif not path.startswith("/assets/"):
            response.headers["Content-Security-Policy"] = CSP_FRONTEND
        return response


class OriginValidationMiddleware(BaseHTTPMiddleware):
    """Bloquea mutaciones cross-site aunque la API escuche en loopback.

    Los navegadores envían ``Origin`` en peticiones mutantes; un formulario
    alojado en un dominio externo no puede falsificarlo. Las herramientas CLI
    sin ``Origin`` siguen funcionando.
    """

    MUTATING = frozenset({"POST", "PUT", "PATCH", "DELETE"})

    def __init__(self, app: Any, *, allowed: frozenset[str]) -> None:
        super().__init__(app)
        self.allowed = allowed

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.method.upper() in self.MUTATING:
            origin = request.headers.get("origin")
            if origin and origin not in self.allowed:
                return JSONResponse(
                    status_code=403,
                    content=error_body("FORBIDDEN", "Origen no permitido"),
                )
        return await call_next(request)


class HostValidationMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: Any, *, enforce: bool) -> None:
        super().__init__(app)
        self.enforce = enforce

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if self.enforce:
            host = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]")
            if host and host not in ALLOWED_HOSTS:
                return JSONResponse(
                    status_code=400,
                    content=error_body("INVALID_HOST", "Host no permitido"),
                )
        return await call_next(request)
