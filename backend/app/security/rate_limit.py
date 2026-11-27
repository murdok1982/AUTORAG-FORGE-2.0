"""Rate limiting en memoria con memoria acotada y métricas.

El limitador es un SlidingWindow por ``(cliente, grupo)``. Para que un atacante
no pueda hacer crecer el diccionario de forma ilimitada (p. ej. rota cabeceras
o usa muchas IPs en una red local), se aplican tres controles:
  1. barrido global periódico de buckets expirados;
  2. límite duro de claves con expulsión de la más antigua;
  3. métricas observables de rechazos, barridos y expulsiones.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.errors import error_body

WINDOW_SECONDS = 60.0
SWEEP_EVERY_CALLS = 256


def _group_for(path: str) -> tuple[str, int]:
    if path.endswith("/ingestion/upload"):
        return "upload", 20
    if path.endswith("/session/login"):
        return "login", 10
    if path.startswith("/api/v1/chat"):
        return "chat", 30
    if any(part in path for part in ("/maintenance", "/settings", "/system/export")):
        return "admin", 30
    return "read", 240


class SlidingWindowLimiter:
    """Ventana deslizante por clave con cota estricta de memoria."""

    def __init__(self, per_minute: int, *, max_keys: int = 10000) -> None:
        self.per_minute = per_minute
        self.max_keys = max(1, max_keys)
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._calls = 0
        self._sweeps = 0
        self._evictions = 0
        self._rejected = 0
        self._allowed = 0

    def _sweep_locked(self, now: float) -> int:
        expired = [
            key
            for key, bucket in self._hits.items()
            if not bucket or now - bucket[-1] > WINDOW_SECONDS
        ]
        for key in expired:
            del self._hits[key]
        self._sweeps += 1
        return len(expired)

    def allow(self, key: str, limit: int) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            self._calls += 1
            if self._calls % SWEEP_EVERY_CALLS == 0:
                self._sweep_locked(now)
            bucket = self._hits.get(key)
            if bucket is None:
                if len(self._hits) >= self.max_keys:
                    self._sweep_locked(now)
                    while len(self._hits) >= self.max_keys:
                        oldest = min(
                            self._hits,
                            key=lambda candidate: self._hits[candidate][-1]
                            if self._hits[candidate]
                            else 0.0,
                        )
                        del self._hits[oldest]
                        self._evictions += 1
                bucket = deque()
                self._hits[key] = bucket
            while bucket and now - bucket[0] > WINDOW_SECONDS:
                bucket.popleft()
            if len(bucket) >= limit:
                self._rejected += 1
                retry_after = max(1, int(WINDOW_SECONDS - (now - bucket[0])))
                return False, retry_after
            bucket.append(now)
            self._allowed += 1
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
            self._calls = 0
            self._sweeps = 0
            self._evictions = 0
            self._rejected = 0
            self._allowed = 0

    def metrics(self) -> dict[str, int]:
        with self._lock:
            return {
                "buckets": len(self._hits),
                "max_keys": self.max_keys,
                "per_minute": self.per_minute,
                "allowed": self._allowed,
                "rejected": self._rejected,
                "evictions": self._evictions,
                "sweeps": self._sweeps,
                "calls": self._calls,
            }


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: Any, *, per_minute: int, max_keys: int = 10000) -> None:
        super().__init__(app)
        self.limiter = SlidingWindowLimiter(per_minute, max_keys=max_keys)

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # Expone el limitador para diagnóstico sin acoplar rutas al middleware.
        request.app.state.rate_limiter = self.limiter
        if request.method == "OPTIONS" or not request.url.path.startswith("/api/"):
            return await call_next(request)
        group, group_limit = _group_for(request.url.path)
        limit = min(self.limiter.per_minute, group_limit)
        client = request.client.host if request.client else "unknown"
        allowed, retry_after = self.limiter.allow(f"{client}:{group}", limit)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content=error_body(
                    "RATE_LIMITED",
                    "Demasiadas peticiones",
                    {"retry_after": retry_after, "group": group},
                ),
                headers={"Retry-After": str(retry_after)},
            )
        response = await call_next(request)
        response.headers["X-RateLimit-Group"] = group
        return response
