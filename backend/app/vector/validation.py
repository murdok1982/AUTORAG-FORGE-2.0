"""Validación estricta de lotes de embeddings antes de escribir en el índice."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from app.core.errors import ValidationError

MAX_REASONABLE_NORM = 1_000_000.0


def validate_vector(vector: Any, *, dim: int, index: int = 0) -> float:
    """Valida dimensión, tipo numérico, finitud y norma; devuelve la norma L2."""
    if not isinstance(vector, Sequence) or isinstance(vector, (str, bytes)):
        raise ValidationError(
            "Embedding inválido: no es una secuencia numérica",
            details={"index": index},
        )
    if len(vector) != dim:
        raise ValidationError(
            "Embedding con dimensión incorrecta",
            details={"index": index, "expected": dim, "received": len(vector)},
        )
    total = 0.0
    for position, value in enumerate(vector):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValidationError(
                "Embedding con valor no numérico",
                details={"index": index, "position": position},
            )
        numeric = float(value)
        if not math.isfinite(numeric):
            raise ValidationError(
                "Embedding con NaN o infinito",
                details={"index": index, "position": position},
            )
        total += numeric * numeric
    norm = math.sqrt(total)
    if norm <= 0.0:
        raise ValidationError(
            "Embedding con norma cero",
            details={"index": index},
        )
    if norm > MAX_REASONABLE_NORM:
        raise ValidationError(
            "Embedding con norma anómalamente alta",
            details={"index": index, "norm": norm},
        )
    return norm


def validate_batch(
    vectors: Sequence[Sequence[float]],
    *,
    expected_count: int,
    dim: int,
    model: str | None = None,
    version: str | None = None,
) -> list[float]:
    """Valida el lote completo; un lote inválido no debe escribirse parcialmente."""
    if len(vectors) != expected_count:
        raise ValidationError(
            "Número de embeddings distinto del número de textos",
            details={
                "expected": expected_count,
                "received": len(vectors),
                "model": model,
                "version": version,
            },
        )
    norms: list[float] = []
    for index, vector in enumerate(vectors):
        norms.append(validate_vector(vector, dim=dim, index=index))
    return norms
