"""Errores de aplicación y envelope uniforme."""

from __future__ import annotations

from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    code = "INTERNAL"
    status_code = 500
    message = "Error interno"

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message or self.message
        self.code = code or self.code
        self.status_code = status_code or self.status_code
        self.details = details or {}
        super().__init__(self.message)


class ValidationError(AppError):
    code = "VALIDATION_ERROR"
    status_code = 422
    message = "Datos de entrada inválidos"


class NotFoundError(AppError):
    code = "NOT_FOUND"
    status_code = 404
    message = "Recurso no encontrado"


class ConflictError(AppError):
    code = "CONFLICT"
    status_code = 409
    message = "Conflicto con el estado actual"


class UnsupportedMediaError(AppError):
    code = "UNSUPPORTED_MEDIA"
    status_code = 415
    message = "Formato de archivo no soportado"


class PayloadTooLargeError(AppError):
    code = "PAYLOAD_TOO_LARGE"
    status_code = 413
    message = "El archivo excede el tamaño permitido"


class RateLimitedError(AppError):
    code = "RATE_LIMITED"
    status_code = 429
    message = "Demasiadas peticiones"


class UnauthorizedError(AppError):
    code = "UNAUTHORIZED"
    status_code = 401
    message = "No autorizado"


class ForbiddenError(AppError):
    code = "FORBIDDEN"
    status_code = 403
    message = "Operación no permitida"


class ServiceUnavailableError(AppError):
    code = "SERVICE_UNAVAILABLE"
    status_code = 503
    message = "Servicio no disponible"


class ModelUnavailableError(AppError):
    code = "MODEL_UNAVAILABLE"
    status_code = 503
    message = "Modelo local no disponible"


def error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or {}}}


async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    headers = {}
    if isinstance(exc, RateLimitedError):
        headers["Retry-After"] = str(exc.details.get("retry_after", 60))
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(exc.code, exc.message, exc.details),
        headers=headers,
    )
