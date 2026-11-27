"""Arranque de servicios de motores (worker, watcher, RAG, evaluación, backup)."""

from __future__ import annotations

import logging

from app.core.container import ServiceContainer

logger = logging.getLogger(__name__)


async def start_services(container: ServiceContainer) -> None:
    """Construye y arranca los servicios de los seis motores.

    Se implementa de forma incremental por fase; al finalizar el proyecto todos
    los servicios están conectados. No se usan stubs: cada servicio se registra
    cuando su implementación está completa y probada.
    """
    container.audit.log("service_start", details={"phase": "foundation"})
    logger.info("Servicios de fundación iniciados")
