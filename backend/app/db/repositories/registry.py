"""Model & Index Registry (ENGINE 12).

Registro unificado y local de artefactos con identidad inmutable, checksum,
dependencias, compatibilidad, procedencia y activación auditable.

Invariantes:
* Un artefacto ``(kind, name, version)`` es inmutable: si cambia su
  configuración, el checksum cambia y el registro rechaza la colisión. Para
  cambiar algo se publica una versión nueva.
* La activación de un modelo de embeddings **no** dispara reindexación: se
  reporta ``requires_reindex`` y la reindexación sigue siendo una acción
  explícita del operador.
* El registro no contiene contenido documental ni secretos.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.utils import new_id, utcnow
from app.db.connection import Database

KINDS = frozenset(
    {
        "model",
        "embedding",
        "reranker",
        "vision",
        "nli",
        "parser",
        "chunking",
        "index",
        "dataset",
        "benchmark",
    }
)
STATUSES = frozenset({"registered", "active", "retired", "failed"})


def artifact_checksum(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _decode(row: dict[str, Any]) -> dict[str, Any]:
    item = dict(row)
    item["config"] = json.loads(item.pop("config_json") or "{}")
    item["dependencies"] = json.loads(item.pop("dependencies_json") or "[]")
    item["compatibility"] = json.loads(item.pop("compatibility_json") or "{}")
    return item


class ArtifactRegistryRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def register(
        self,
        kind: str,
        name: str,
        version: str,
        *,
        config: dict[str, Any] | None = None,
        dependencies: list[str] | None = None,
        compatibility: dict[str, Any] | None = None,
        status: str = "registered",
        provenance: str = "local",
    ) -> dict[str, Any]:
        if kind not in KINDS:
            raise ValidationError(
                "Tipo de artefacto no soportado", details={"supported": sorted(KINDS)}
            )
        if status not in STATUSES:
            raise ValidationError("Estado de artefacto no soportado")
        clean_name = name.strip()
        clean_version = version.strip()
        if not clean_name or not clean_version:
            raise ValidationError("Nombre y versión son obligatorios")
        payload = {
            "kind": kind,
            "name": clean_name,
            "version": clean_version,
            "config": config or {},
            "dependencies": sorted(dependencies or []),
            "compatibility": compatibility or {},
        }
        checksum = artifact_checksum(payload)
        existing = self.db.query_one(
            "SELECT * FROM artifact_registry WHERE kind=? AND name=? AND version=?",
            (kind, clean_name, clean_version),
        )
        if existing:
            if existing["checksum"] != checksum:
                raise ConflictError(
                    "El artefacto ya existe con otra configuración; publica una versión nueva",
                    details={"artifact_id": existing["id"]},
                )
            return _decode(existing)
        artifact_id = new_id("art")
        now = utcnow()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO artifact_registry(
                    id, kind, name, version, checksum, config_json, dependencies_json,
                    compatibility_json, status, provenance, created_at, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    artifact_id,
                    kind,
                    clean_name,
                    clean_version,
                    checksum,
                    json.dumps(payload["config"], ensure_ascii=False, sort_keys=True),
                    json.dumps(payload["dependencies"]),
                    json.dumps(payload["compatibility"], ensure_ascii=False, sort_keys=True),
                    status,
                    provenance,
                    now,
                    now,
                ),
            )
        row = self.db.query_one("SELECT * FROM artifact_registry WHERE id=?", (artifact_id,))
        assert row is not None
        return _decode(row)

    def items(self, *, kind: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if kind:
            clauses.append("kind=?")
            params.append(kind)
        if status:
            clauses.append("status=?")
            params.append(status)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.db.query_all(
            f"SELECT * FROM artifact_registry{where} ORDER BY kind, name, created_at DESC",
            tuple(params),
        )
        return [_decode(row) for row in rows]

    def get(self, artifact_id: str) -> dict[str, Any]:
        row = self.db.query_one("SELECT * FROM artifact_registry WHERE id=?", (artifact_id,))
        if not row:
            raise NotFoundError("Artefacto no encontrado")
        return _decode(row)

    def activate(
        self, kind: str, artifact_id: str, *, reason: str | None = None
    ) -> dict[str, Any]:
        artifact = self.get(artifact_id)
        if artifact["kind"] != kind:
            raise ValidationError(
                "El artefacto no pertenece al tipo indicado",
                details={"expected": kind, "actual": artifact["kind"]},
            )
        if artifact["status"] in {"retired", "failed"}:
            raise ConflictError("No se puede activar un artefacto retirado o fallido")
        previous = self.active(kind)
        now = utcnow()
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE artifact_registry SET status='registered', updated_at=? "
                "WHERE kind=? AND status='active'",
                (now, kind),
            )
            conn.execute(
                "UPDATE artifact_registry SET status='active', updated_at=? WHERE id=?",
                (now, artifact_id),
            )
            conn.execute(
                "INSERT INTO artifact_activations(kind, artifact_id, activated_at, reason) "
                "VALUES (?,?,?,?)",
                (kind, artifact_id, now, (reason or "")[:500]),
            )
        requires_reindex = False
        if kind in {"embedding", "index"} and previous and previous["id"] != artifact_id:
            previous_dim = int(previous.get("config", {}).get("dim", 0) or 0)
            current_dim = int(artifact.get("config", {}).get("dim", 0) or 0)
            requires_reindex = bool(previous_dim and current_dim and previous_dim != current_dim)
        return {
            "active": self.get(artifact_id),
            "previous": previous,
            "requires_reindex": requires_reindex,
            "note": (
                "La activación es un cambio de referencia del registro; la reindexación "
                "vectorial es una acción explícita independiente."
                if requires_reindex
                else "Activación registrada."
            ),
        }

    def active(self, kind: str) -> dict[str, Any] | None:
        row = self.db.query_one(
            """
            SELECT r.* FROM artifact_activations a
            JOIN artifact_registry r ON r.id = a.artifact_id
            WHERE a.kind = ?
            ORDER BY a.id DESC LIMIT 1
            """,
            (kind,),
        )
        return _decode(row) if row else None

    def history(self, kind: str, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.db.query_all(
            """
            SELECT a.id AS activation_id, a.activated_at, a.reason,
                   r.id AS artifact_id, r.name, r.version, r.status, r.checksum
            FROM artifact_activations a
            JOIN artifact_registry r ON r.id = a.artifact_id
            WHERE a.kind = ?
            ORDER BY a.id DESC LIMIT ?
            """,
            (kind, limit),
        )
        return [dict(row) for row in rows]

    def summary(self) -> dict[str, Any]:
        rows = self.db.query_all(
            "SELECT kind, status, COUNT(*) AS total FROM artifact_registry "
            "GROUP BY kind, status"
        )
        by_kind: dict[str, dict[str, int]] = {}
        for row in rows:
            by_kind.setdefault(row["kind"], {})[row["status"]] = int(row["total"])
        active: dict[str, str] = {}
        for kind in sorted(by_kind):
            current = self.active(kind)
            if current:
                active[kind] = str(current["version"])
        return {"by_kind": by_kind, "active": active, "total": sum(
            sum(statuses.values()) for statuses in by_kind.values()
        )}


def seed_registry(container: Any) -> dict[str, int]:
    """Registra de forma idempotente los artefactos conocidos del sistema."""
    from app.ingestion.parsers.registry import parser_manifest
    from app.pipeline.chunking import CHUNKING_VERSION

    registry: ArtifactRegistryRepository = container.artifacts
    settings = container.settings
    registered = 0
    for parser in parser_manifest():
        registry.register(
            "parser",
            parser["format"],
            parser["version"],
            config={"format": parser["format"]},
            provenance="builtin",
        )
        registered += 1
    registry.register(
        "chunking",
        "semantic",
        CHUNKING_VERSION,
        config={"type": "semantic"},
        provenance="builtin",
    )
    registered += 1
    registry.register(
        "embedding",
        settings.ollama_embed_model,
        container.embeddings.version,
        config={"dim": container.embeddings.dim, "backend": container.embeddings.backend},
        compatibility={"reindex_required_on_change": True},
        provenance="local",
    )
    registry.register(
        "model",
        "chat",
        settings.ollama_chat_model,
        config={"role": "chat"},
        provenance="local",
    )
    registry.register(
        "reranker",
        "local",
        settings.ollama_rerank_model,
        config={"role": "reranker"},
        provenance="local",
    )
    registry.register(
        "vision",
        "local",
        settings.ollama_vlm_model,
        config={"role": "vision"},
        provenance="local",
    )
    registry.register(
        "index",
        "chunks",
        container.embeddings.version,
        config={"dim": container.embeddings.dim, "collection": container.collection},
        dependencies=[f"embedding:{container.embeddings.version}"],
        compatibility={"reindex_required_on_change": True},
        provenance="derived",
    )
    registered += 4
    # Datasets y benchmarks registrados a partir de evaluaciones persistidas.
    rows = container.db.query_all("SELECT name, dataset_json FROM evaluations LIMIT 200")
    for row in rows:
        try:
            dataset = json.loads(row["dataset_json"] or "{}")
        except json.JSONDecodeError:
            continue
        dataset_name = str(dataset.get("name") or "dataset-local")
        registry.register(
            "dataset",
            dataset_name,
            str(dataset.get("version") or "v1"),
            config={"cases": len(dataset.get("cases", []))},
            provenance="evaluation",
        )
        registered += 1
    # Activa los artefactos operativos actuales (una sola vez por kind).
    for kind, name, version in (
        ("embedding", settings.ollama_embed_model, container.embeddings.version),
        ("chunking", "semantic", CHUNKING_VERSION),
        ("index", "chunks", container.embeddings.version),
        ("model", "chat", settings.ollama_chat_model),
    ):
        if registry.active(kind) is None:
            artifact = next(
                (
                    item
                    for item in registry.items(kind=kind)
                    if item["name"] == name and item["version"] == version
                ),
                None,
            )
            if artifact:
                registry.activate(kind, artifact["id"], reason="bootstrap")
    return {"registered": registered}
