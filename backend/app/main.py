"""Fábrica de la aplicación FastAPI."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.router import api_router
from app.config import REPO_ROOT, Settings, get_settings
from app.core.container import ServiceContainer
from app.core.errors import (
    AppError,
    NotFoundError,
    app_error_handler,
    error_body,
)
from app.core.logging import setup_logging
from app.security.headers import (
    HostValidationMiddleware,
    OriginValidationMiddleware,
    SecurityHeadersMiddleware,
)
from app.security.rate_limit import RateLimitMiddleware

logger = logging.getLogger(__name__)
FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        setup_logging(config.log_level, config.logs_path)
        container = ServiceContainer(config)
        app.state.container = container
        await container.startup()
        from app.bootstrap import start_services

        await start_services(container)
        logger.info("AutoRAG-Forge iniciado", extra={"extra_data": {"bind": config.host}})
        try:
            yield
        finally:
            await container.shutdown()
            logger.info("AutoRAG-Forge detenido")

    app = FastAPI(
        title="AutoRAG-Forge 3.0",
        version="3.0.0",
        description=(
            "Plataforma local de inteligencia documental: ingesta, indexación híbrida, "
            "GraphRAG, evaluación y trazabilidad de citas."
        ),
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-API-Token", "X-CSRF-Token", "Accept"],
        expose_headers=["X-Request-ID", "X-RateLimit-Group"],
    )
    app.add_middleware(
        RateLimitMiddleware,
        per_minute=config.rate_limit_per_minute,
        max_keys=config.rate_limit_max_keys,
    )
    app.add_middleware(HostValidationMiddleware, enforce=config.is_loopback)
    local_origins = set(config.cors_origins)
    local_origins.update(
        {
            f"http://127.0.0.1:{config.port}",
            f"http://localhost:{config.port}",
            f"http://[::1]:{config.port}",
        }
    )
    app.add_middleware(OriginValidationMiddleware, allowed=frozenset(local_origins))
    app.add_middleware(SecurityHeadersMiddleware)

    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        return await app_error_handler(request, exc)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = [
            {
                "loc": list(error.get("loc", [])),
                "msg": error.get("msg", ""),
                "type": error.get("type", ""),
            }
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=error_body(
                "VALIDATION_ERROR", "Datos de entrada inválidos", {"fields": details}
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            413: "PAYLOAD_TOO_LARGE",
            415: "UNSUPPORTED_MEDIA",
        }.get(exc.status_code, "HTTP_ERROR")
        return JSONResponse(
            status_code=exc.status_code,
            content=error_body(code, str(exc.detail)),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "Error no controlado",
            exc_info=exc,
            extra={"extra_data": {"path": request.url.path}},
        )
        return JSONResponse(
            status_code=500,
            content=error_body("INTERNAL", "Error interno del servidor"),
        )

    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(api_router)

    @app.get("/api/v1/docs", include_in_schema=False)
    async def api_docs() -> HTMLResponse:
        schema = app.openapi()
        rows = []
        for path, methods in sorted(schema.get("paths", {}).items()):
            for method in methods:
                if method.upper() in {"GET", "POST", "PATCH", "DELETE", "PUT"}:
                    rows.append(
                        f"<li><strong>{method.upper()}</strong> <code>{path}</code></li>"
                    )
        html = (
            "<!doctype html><html lang='es'><head><meta charset='utf-8'>"
            "<title>AutoRAG-Forge API</title></head><body>"
            "<h1>AutoRAG-Forge 3.0 — API v1</h1>"
            f"<p>OpenAPI: <a href='/api/v1/openapi.json'>/api/v1/openapi.json</a></p>"
            f"<ul>{''.join(rows)}</ul></body></html>"
        )
        return HTMLResponse(html)

    _mount_frontend(app)
    return app


def _mount_frontend(app: FastAPI) -> None:
    index = FRONTEND_DIST / "index.html"

    @app.get("/", include_in_schema=False)
    async def root() -> Any:
        if index.exists():
            return FileResponse(index)
        return JSONResponse(
            {
                "name": "AutoRAG-Forge 3.0",
                "status": "api-only",
                "openapi": "/api/v1/openapi.json",
                "message": "Frontend no compilado. Ejecuta: cd frontend && npm run build",
            }
        )

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str) -> Any:
        if full_path.startswith("api/"):
            raise NotFoundError("Ruta de API no encontrada")
        dist = FRONTEND_DIST.resolve()
        candidate = (FRONTEND_DIST / full_path).resolve()
        if (
            full_path
            and candidate.is_file()
            and candidate.is_relative_to(dist)
        ):
            return FileResponse(candidate)
        if index.exists():
            return FileResponse(index)
        raise NotFoundError("Recurso no encontrado")


app = create_app()
