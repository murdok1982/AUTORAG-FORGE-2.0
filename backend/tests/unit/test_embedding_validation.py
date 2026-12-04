"""Validación de lotes de embeddings antes de escribir en Qdrant."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from app.core.errors import ValidationError
from app.vector.store import VectorStore
from app.vector.validation import validate_batch, validate_vector


def test_valid_vector_returns_norm() -> None:
    assert validate_vector([3.0, 4.0], dim=2) == pytest.approx(5.0)


def test_batch_validates_count_and_dimension() -> None:
    norms = validate_batch([[1.0, 0.0], [0.0, 2.0]], expected_count=2, dim=2)
    assert norms == [1.0, 2.0]
    with pytest.raises(ValidationError, match="Número"):
        validate_batch([[1.0, 0.0]], expected_count=2, dim=2)
    with pytest.raises(ValidationError, match="dimensión"):
        validate_batch([[1.0, 0.0]], expected_count=1, dim=3)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_non_finite_values_are_rejected(value: float) -> None:
    with pytest.raises(ValidationError, match="NaN"):
        validate_vector([1.0, value], dim=2)


def test_zero_norm_is_rejected() -> None:
    with pytest.raises(ValidationError, match="norma cero"):
        validate_vector([0.0, 0.0], dim=2)


@pytest.mark.parametrize("value", [True, "1.0", None, [1.0]])
def test_non_numeric_values_are_rejected(value: object) -> None:
    with pytest.raises(ValidationError):
        validate_vector([1.0, value], dim=2)  # type: ignore[list-item]


def test_vector_store_rejects_invalid_batch_before_qdrant(tmp_path: Path) -> None:
    store = VectorStore(tmp_path / "qdrant")
    store.available = True
    with pytest.raises(ValidationError, match="dimensión"):
        store.upsert(
            "col",
            [{"id": "a", "vector": [1.0]}, {"id": "b", "vector": [1.0, 2.0]}],
            dim=2,
        )
    with pytest.raises(ValidationError, match="NaN"):
        store.upsert("col", [{"id": "a", "vector": [math.nan, 1.0]}], dim=2)
    with pytest.raises(ValidationError, match="identificador"):
        store.upsert("col", [{"vector": [1.0, 0.0]}], dim=2)
