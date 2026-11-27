"""Sesión administrativa local: login con cookie HttpOnly, CSRF y revocación."""

from __future__ import annotations

import logging
import secrets
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from app.api.deps import get_container, require_admin
from app.config import Settings
from app.core.container import ServiceContainer
from app.core.errors import ForbiddenError, UnauthorizedError
from app.db.repositories.sessions import CSRF_HEADER, SESSION_COOKIE

logger = logging.getLogger(__name__)
router = APIRouter(tags=["session"])

LOOPBACK_CLIENTS = frozenset({"127.0.0.1", "::1", "localhost", "testclient"})
CSRF_COOKIE = "autorag_csrf"


class LoginPayload(BaseModel):
    token: str = Field(default="", max_length=512)


def _is_https(request: Request) -> bool:
    forwarded = request.headers.get("x-forwarded-proto", "")
    return request.url.scheme == "https" or forwarded == "https"


def _same_site(request: Request, settings: Settings) -> bool:
    origin = request.headers.get("origin")
    if not origin:
        return True
    from app.api.deps import allowed_origins

    return origin in allowed_origins(settings)


def _set_cookie(
    response: Response, request: Request, session: dict[str, Any], ttl_minutes: int
) -> None:
    response.set_cookie(
        key=SESSION_COOKIE,
        value=str(session["token"]),
        max_age=max(60, ttl_minutes * 60),
        httponly=True,
        secure=_is_https(request),
        samesite="strict",
        path="/",
    )
    # Double-submit: el CSRF debe ser legible por el mismo origen para enviarlo
    # como cabecera, pero no es una credencial de sesión.
    response.set_cookie(
        key=CSRF_COOKIE,
        value=str(session["csrf_token"]),
        max_age=max(60, ttl_minutes * 60),
        httponly=False,
        secure=_is_https(request),
        samesite="strict",
        path="/",
    )


@router.post("/session/login")
async def login(
    payload: LoginPayload,
    request: Request,
    response: Response,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    settings = container.settings
    client_host = request.client.host if request.client else "unknown"
    if not _same_site(request, settings):
        raise ForbiddenError("Origen no permitido para iniciar sesión")
    if settings.api_token:
        if not payload.token or not secrets.compare_digest(payload.token, settings.api_token):
            container.audit.log(
                "session_login_failed",
                details={"reason": "invalid_token"},
                ip=client_host,
            )
            raise UnauthorizedError("Token administrativo inválido")
    elif client_host not in LOOPBACK_CLIENTS:
        # Sin token configurado solo se permite crear sesión desde loopback.
        raise UnauthorizedError("Inicio de sesión solo permitido desde loopback")

    session = container.sessions.create(
        ttl_minutes=settings.session_ttl_minutes,
        ip=client_host,
        user_agent=request.headers.get("user-agent"),
    )
    _set_cookie(response, request, session, settings.session_ttl_minutes)
    container.audit.log("session_login", ip=client_host)
    return {
        "authenticated": True,
        "csrf_token": session["csrf_token"],
        "expires_at": session["expires_at"],
        "session_id": session["id"],
        "ttl_minutes": settings.session_ttl_minutes,
        "token_required": bool(settings.api_token),
    }


@router.get("/session")
async def status(
    request: Request, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    settings = container.settings
    token = request.cookies.get(SESSION_COOKIE, "")
    session = container.sessions.find_valid(token) if token else None
    if session is None:
        return {
            "authenticated": False,
            "token_required": bool(settings.api_token),
            "csrf_token": None,
            "expires_at": None,
        }
    return {
        "authenticated": True,
        "token_required": bool(settings.api_token),
        "csrf_token": None,
        "expires_at": session["expires_at"],
        "session_id": session["id"],
        "csrf_header": CSRF_HEADER,
        "csrf_cookie": CSRF_COOKIE,
    }


@router.post("/session/rotate")
async def rotate(
    request: Request,
    response: Response,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    require_admin(request)
    settings = container.settings
    session = getattr(request.state, "admin_session", None)
    if session is None:
        raise UnauthorizedError("Se requiere una sesión para rotar")
    rotated = container.sessions.rotate(session, ttl_minutes=settings.session_ttl_minutes)
    _set_cookie(response, request, rotated, settings.session_ttl_minutes)
    container.audit.log("session_rotated", details={"previous": session["id"]})
    return {
        "authenticated": True,
        "csrf_token": rotated["csrf_token"],
        "expires_at": rotated["expires_at"],
        "session_id": rotated["id"],
    }


@router.post("/session/logout")
async def logout(
    request: Request,
    response: Response,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    require_admin(request)
    token = request.cookies.get(SESSION_COOKIE, "")
    revoked = container.sessions.revoke_token(token) if token else False
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    container.audit.log("session_logout", details={"revoked": revoked})
    return {"authenticated": False, "revoked": revoked}


@router.post("/session/revoke-all")
async def revoke_all(
    request: Request, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    require_admin(request)
    session = getattr(request.state, "admin_session", None)
    keep = str(session["id"]) if session else None
    revoked = container.sessions.revoke_all(keep_id=keep)
    container.audit.log("session_revoke_all", details={"revoked": revoked})
    return {"revoked": revoked}


@router.get("/session/list", dependencies=[Depends(require_admin)])
async def list_sessions(container: ServiceContainer = Depends(get_container)) -> dict[str, Any]:
    return {
        "items": container.sessions.list_active(),
        "stats": container.sessions.stats(),
    }
