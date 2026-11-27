"""Arranque de servicios de motores (worker, watcher, RAG, evaluación, backup)."""

from __future__ import annotations

import logging

from app.backup.service import BackupService
from app.core.container import ServiceContainer
from app.evaluation.runner import EvaluationService
from app.graph.analysis import CrossAnalysisService
from app.graph.ingest import GraphIngestService
from app.ingestion.assets import AssetService
from app.ingestion.service import IngestionService
from app.pipeline.crosslink import CrossLinkService
from app.pipeline.indexing import IndexingService
from app.pipeline.runner import PipelineRunner
from app.pipeline.summarize import SummaryService
from app.pipeline.watcher import InboxWatcher
from app.pipeline.worker import Worker
from app.rag.service import RagService

logger = logging.getLogger(__name__)


async def start_services(container: ServiceContainer) -> None:
    """Construye y arranca los servicios de los seis motores."""
    container.assets = AssetService(container.settings, container.db, container.llm)
    container.indexing = IndexingService(container)
    container.ingestion = IngestionService(container)
    container.graph_ingest = GraphIngestService(container)
    container.summaries = SummaryService(container)
    container.analysis = CrossAnalysisService(container)
    container.crosslink = CrossLinkService(container)
    container.runner = PipelineRunner(container)
    container.rag = RagService(container)
    container.evaluation = EvaluationService(container)
    container.backup = BackupService(container)

    if container.settings.worker_enabled:
        container.worker = Worker(container, container.runner)
        await container.worker.start()
    if container.settings.watcher_enabled:
        container.watcher = InboxWatcher(container)
        await container.watcher.start()
    container.audit.log(
        "service_start",
        details={
            "worker": bool(container.worker),
            "watcher": bool(container.watcher),
            "embedding": container.embeddings.version,
        },
    )
    logger.info("Servicios de motores iniciados")
