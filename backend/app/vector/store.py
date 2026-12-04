"""Almacén vectorial Qdrant local con colecciones versionadas."""

from __future__ import annotations

import logging
import re
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from app.core.errors import ValidationError
from app.vector.validation import validate_vector

logger = logging.getLogger(__name__)


def collection_name(version: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9_]+", "_", version).strip("_").lower()
    return f"chunks_{safe}"[:120]


def point_id_for(key: str) -> str:
    """Qdrant exige UUID o entero; se deriva un UUID determinista del chunk_id."""
    try:
        return str(uuid.UUID(key))
    except ValueError:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"autorag:{key}"))


@dataclass
class VectorHit:
    chunk_id: str
    score: float
    payload: dict[str, Any]


class VectorStore:
    """Envoltura de Qdrant en modo local persistente."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._client: QdrantClient | None = None
        self._lock = threading.RLock()
        self.available = False
        self.error: str | None = None

    def initialize(self) -> None:
        with self._lock:
            if self._client is not None:
                return
            self.path.mkdir(parents=True, exist_ok=True)
            try:
                self._client = QdrantClient(path=str(self.path))
                self._client.get_collections()
                self.available = True
                self.error = None
            except Exception as exc:  # pragma: no cover - depende del entorno
                self._client = None
                self.available = False
                self.error = f"{type(exc).__name__}: {exc}"
                logger.error("Qdrant local no disponible: %s", self.error)

    @property
    def client(self) -> QdrantClient:
        if self._client is None:
            raise RuntimeError("Qdrant no inicializado")
        return self._client

    def close(self) -> None:
        with self._lock:
            if self._client is not None:
                self._client.close()
                self._client = None
            self.available = False

    def ensure_collection(self, name: str, dim: int) -> bool:
        if not self.available:
            return False
        with self._lock:
            try:
                if not self.client.collection_exists(name):
                    self.client.create_collection(
                        collection_name=name,
                        vectors_config=qm.VectorParams(size=dim, distance=qm.Distance.COSINE),
                        on_disk_payload=True,
                    )
                return True
            except Exception as exc:  # pragma: no cover
                self.error = f"{type(exc).__name__}: {exc}"
                logger.error("No se pudo crear la colección %s: %s", name, self.error)
                return False

    def upsert(
        self, name: str, points: list[dict[str, Any]], *, dim: int | None = None
    ) -> int:
        if not self.available or not points:
            return 0
        expected_dim = dim
        if expected_dim is None:
            first_vector = points[0].get("vector")
            if not isinstance(first_vector, list) or not first_vector:
                raise ValidationError("Punto vectorial sin vector válido")
            expected_dim = len(first_vector)
        payload_points: list[qm.PointStruct] = []
        for index, point in enumerate(points):
            if not point.get("id"):
                raise ValidationError(
                    "Punto vectorial sin identificador", details={"index": index}
                )
            vector = point.get("vector")
            if not isinstance(vector, list):
                raise ValidationError(
                    "Punto vectorial sin vector válido", details={"index": index}
                )
            validate_vector(vector, dim=expected_dim, index=index)
            payload_points.append(
                qm.PointStruct(
                    id=point_id_for(str(point["id"])),
                    vector=[float(value) for value in vector],
                    payload=point.get("payload", {}),
                )
            )
        with self._lock:
            self.client.upsert(collection_name=name, points=payload_points, wait=True)
        return len(payload_points)

    def delete_points(self, name: str, ids: list[str]) -> None:
        if not self.available or not ids:
            return
        with self._lock:
            if not self.client.collection_exists(name):
                return
            self.client.delete(
                collection_name=name,
                points_selector=qm.PointIdsList(
                    points=[point_id_for(str(i)) for i in ids]
                ),
                wait=True,
            )

    def delete_document(self, name: str, doc_id: str) -> None:
        if not self.available:
            return
        with self._lock:
            if not self.client.collection_exists(name):
                return
            self.client.delete(
                collection_name=name,
                points_selector=qm.FilterSelector(
                    filter=qm.Filter(
                        must=[qm.FieldCondition(key="doc_id", match=qm.MatchValue(value=doc_id))]
                    )
                ),
                wait=True,
            )

    def search(
        self,
        name: str,
        vector: list[float],
        *,
        limit: int = 40,
        doc_ids: list[str] | None = None,
    ) -> list[VectorHit]:
        if not self.available or not vector:
            return []
        query_filter = None
        if doc_ids is not None:
            if not doc_ids:
                return []
            query_filter = qm.Filter(
                must=[qm.FieldCondition(key="doc_id", match=qm.MatchAny(any=doc_ids))]
            )
        with self._lock:
            if not self.client.collection_exists(name):
                return []
            response = self.client.query_points(
                collection_name=name,
                query=vector,
                limit=limit,
                query_filter=query_filter,
                with_payload=True,
            )
        hits: list[VectorHit] = []
        for point in response.points:
            payload = point.payload or {}
            hits.append(
                VectorHit(
                    chunk_id=str(payload.get("chunk_id", point.id)),
                    score=float(point.score),
                    payload=dict(payload),
                )
            )
        return hits

    def count(self, name: str) -> int:
        if not self.available:
            return 0
        with self._lock:
            try:
                if not self.client.collection_exists(name):
                    return 0
                return int(self.client.count(collection_name=name, exact=True).count)
            except Exception:  # pragma: no cover
                return 0

    def list_collections(self) -> list[str]:
        if not self.available:
            return []
        with self._lock:
            try:
                return [c.name for c in self.client.get_collections().collections]
            except Exception:  # pragma: no cover
                return []

    def drop_collection(self, name: str) -> None:
        if not self.available:
            return
        with self._lock:
            try:
                if self.client.collection_exists(name):
                    self.client.delete_collection(name)
            except Exception:  # pragma: no cover
                logger.warning("No se pudo eliminar la colección %s", name)

    def snapshot_to(self, name: str, destination: Path) -> bool:
        """Copia los puntos de la colección a JSONL como respaldo lógico."""
        if not self.available:
            return False
        import json

        destination.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, destination.open("w", encoding="utf-8") as handle:
            offset = None
            while True:
                records, offset = self.client.scroll(
                    collection_name=name,
                    limit=256,
                    offset=offset,
                    with_payload=True,
                    with_vectors=True,
                )
                for record in records:
                    handle.write(
                        json.dumps(
                            {
                                "id": str(record.id),
                                "vector": record.vector,
                                "payload": record.payload or {},
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                if offset is None:
                    break
        return True

    def health(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "error": self.error,
            "collections": self.list_collections(),
        }
