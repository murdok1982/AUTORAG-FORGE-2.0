"""Utilidades comunes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime


def utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:20]}"


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def estimate_tokens(text: str) -> int:
    """Estimación conservadora: ~4 caracteres por token."""
    return max(1, (len(text) + 3) // 4)
