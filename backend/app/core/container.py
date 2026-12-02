"""Contenedor de servicios y estado de la aplicación."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime
from typing import Any

from app.config import Settings
from app.core.events import EventBus
from app.db.connection import Database
from app.db.migrate import migrate
from app.db.repositories.chat import ChatRepository
from app.db.repositories.chunks import ChunkRepository
from app.db.repositories.documents import DocumentRepository
from app.db.repositories.graph import GraphRepository
from app.db.repositories.indexing import IndexVersionRepository, OutboxRepository
from app.db.repositories.jobs import JobRepository
from app.db.repositories.memory import MemoryRepository
from app.db.repositories.registry import ArtifactRegistryRepository, seed_registry
from app.db.repositories.sessions import SessionRepository
from app.db.repositories.settings import AuditRepository, SettingsRepository
from app.llm.ollama import OllamaClient
from app.observability.history import MetricsHistory
from app.resources.manager import ResourceManager
from app.vector.embeddings import EmbeddingEngine
from app.vector.store import VectorStore, collection_name

logger = logging.getLogger(__name__)


class ServiceContainer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        settings.ensure_directories()
        self.started_at = time.time()
        self.db = Database(settings.db_path)
        migrate(self.db)
        self.events = EventBus()
        self.resources = ResourceManager(settings.storage_path, settings.resource_profile)
        self.llm = OllamaClient(settings)
        self.embeddings = EmbeddingEngine(settings, self.llm)
        self.vector = VectorStore(settings.qdrant_path)

        self.documents = DocumentRepository(self.db)
        self.chunks = ChunkRepository(self.db)
        self.jobs = JobRepository(self.db)
        self.graph = GraphRepository(self.db)
        self.chat = ChatRepository(self.db)
        self.settings_repo = SettingsRepository(self.db)
        self.audit = AuditRepository(self.db)
        self.sessions = SessionRepository(self.db)
        self.history = MetricsHistory(self.db)
        self.outbox = OutboxRepository(self.db)
        self.index_versions = IndexVersionRepository(self.db)
        self.artifacts = ArtifactRegistryRepository(self.db)
        self.memory = MemoryRepository(self.db)

        # Servicios de motores (se asignan al construirse, sin ciclos).
        self.assets: Any = None
        self.indexing: Any = None
        self.ingestion: Any = None
        self.graph_ingest: Any = None
        self.summaries: Any = None
        self.analysis: Any = None
        self.crosslink: Any = None
        self.runner: Any = None
        self.rag: Any = None
        self.evaluation: Any = None
        self.backup: Any = None
        self.worker: Any = None
        self.watcher: Any = None
        self.llm_semaphore = asyncio.Semaphore(settings.max_concurrent_llm_calls)
        self._started = False

    @property
    def collection(self) -> str:
        return collection_name(self.embeddings.version)

    async def startup(self) -> None:
        if self._started:
            return
        await self.embeddings.initialize()
        self.vector.initialize()
        if self.vector.available:
            self.vector.ensure_collection(self.collection, self.embeddings.dim)
        self.index_versions.ensure(
            kind="chunks",
            version=self.embeddings.version,
            collection=self.collection,
            dim=self.embeddings.dim,
            model=self.embeddings.version,
        )
        self.sessions.purge_expired()
        await self._refresh_model_registry()
        seed_registry(self)
        self._started = True
        logger.info(
            "Contenedor iniciado",
            extra={
                "extra_data": {
                    "embedding": self.embeddings.version,
                    "qdrant": self.vector.available,
                }
            },
        )

    async def _refresh_model_registry(self) -> None:
        health = await self.llm.health(force=True, fast=True)
        for model in health.models:
            role = "chat"
            name = model.name
            if "embed" in name or "bge-m3" in name or "nomic" in name:
                role = "embedding"
            elif "vl" in name:
                role = "vision"
            elif "rerank" in name:
                role = "reranker"
            self.settings_repo.register_model(
                role, name, available=True, meta={"size": model.size, "digest": model.digest}
            )
        self.settings_repo.register_model(
            "embedding",
            self.embeddings.version,
            dim=self.embeddings.dim,
            available=True,
            meta={"backend": self.embeddings.backend, "fallback": self.embeddings.is_fallback},
        )

    async def shutdown(self) -> None:
        if self.worker is not None:
            await self.worker.stop()
        if self.watcher is not None:
            await self.watcher.stop()
        await self.llm.close()
        self.vector.close()
        self._started = False

    async def health(self) -> dict[str, Any]:
        db_ok = True
        db_error = None
        counts: dict[str, Any] = {}
        try:
            integrity = self.db.integrity_check()
            db_ok = integrity == "ok"
            counts = {
                "documents": int(self.documents.stats()["total"]),
                "chunks": self.chunks.count(),
                "jobs_queued": self.jobs.stats()["queued"],
            }
        except Exception as exc:  # pragma: no cover
            db_ok = False
            db_error = self.db.sanitized_error(exc)
        ollama = await self.llm.health()
        qdrant_ok = self.vector.available
        worker_state = "disabled"
        if self.worker is not None:
            worker_state = "running" if self.worker.running else "stopped"
        ocr = _module_available("rapidocr_onnxruntime")
        vlm_requested = self.settings.vlm_enabled in {"true", "auto"}
        vlm_models = [m.name for m in ollama.models if "vl" in m.name]
        vlm_available = bool(vlm_models) and vlm_requested
        engine_states = {
            "database": {"status": "ok" if db_ok else "error", "error": db_error},
            "fts": {"status": "ok" if db_ok else "unknown"},
            "qdrant": {
                "status": "ok" if qdrant_ok else "degraded",
                **self.vector.health(),
            },
            "ollama": {
                "status": "ok" if ollama.available else "unavailable",
                "models": [m.name for m in ollama.models],
                "latency_ms": ollama.latency_ms,
                "error": ollama.error,
            },
            "ocr": {"status": "ok" if ocr else "unavailable"},
            "vlm": {"status": "ok" if vlm_available else "unavailable", "models": vlm_models},
            "worker": {"status": worker_state},
        }
        degraded = (
            not db_ok
            or not qdrant_ok
            or not ollama.available
            or not ocr
            or worker_state not in {"running", "disabled"}
        )
        return {
            "status": "degraded" if degraded else "ok",
            "version": "3.0.0",
            "started_at": datetime.fromtimestamp(self.started_at, UTC).isoformat(),
            "uptime_s": round(time.time() - self.started_at, 1),
            "engines": engine_states,
            "embeddings": {
                "version": self.embeddings.version,
                "backend": self.embeddings.backend,
                "dim": self.embeddings.dim,
                "fallback": self.embeddings.is_fallback,
            },
            "resources": self.resources.snapshot().as_dict(),
            "counts": counts,
            "outbox": self.outbox.stats(),
            "dead_letters": self.jobs.stats()["dead_letters"],
        }

    def uptime(self) -> float:
        return round(time.time() - self.started_at, 1)


def _module_available(name: str) -> bool:
    import importlib.util

    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False
