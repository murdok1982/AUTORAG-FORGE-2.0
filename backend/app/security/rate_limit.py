"""Rate limiting en memoria por IP y grupo de endpoint."""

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


def _group_for(path: str) -> tuple[str, int]:
    if path.endswith("/ingestion/upload"):
        return "upload", 20
    if path.startswith("/api/v1/chat"):
        return "chat", 30
    if any(part in path for part in ("/maintenance", "/settings", "/system/export")):
        return "admin", 30
    return "read", 240


class SlidingWindowLimiter:
    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int) -> tuple[bool, int]:
        now = time.monotonic()
        window = 60.0
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            while bucket and now - bucket[0] > window:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(window - (now - bucket[0])))
                return False, retry_after
            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: Any, *, per_minute: int) -> None:
        super().__init__(app)
        self.limiter = SlidingWindowLimiter(per_minute)

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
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
