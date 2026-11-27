"""Worker de la cola persistente con leases, heartbeats y recuperación."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import socket
from typing import Any

from app.core.container import ServiceContainer
from app.pipeline.runner import JobCancelled, PipelineRunner

logger = logging.getLogger(__name__)


class Worker:
    def __init__(self, container: ServiceContainer, runner: PipelineRunner) -> None:
        self.container = container
        self.runner = runner
        self.running = False
        self.owner = f"{socket.gethostname()}-{os.getpid()}"
        self._tasks: list[asyncio.Task[None]] = []
        self.last_error: str | None = None
        self.processed = 0
        self.paused = False

    async def start(self) -> None:
        if self.running:
            return
        self.running = True
        self._tasks = [
            asyncio.create_task(self._loop(index), name=f"autorag-worker-{index}")
            for index in range(max(1, self.container.settings.max_concurrent_jobs))
        ]
        logger.info("Worker iniciado", extra={"extra_data": {"owner": self.owner}})

    async def stop(self) -> None:
        self.running = False
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._tasks = []
        logger.info("Worker detenido")

    async def _loop(self, index: int) -> None:
        settings = self.container.settings
        recover_interval = 10.0
        last_recover = 0.0
        loop = asyncio.get_running_loop()
        while self.running:
            try:
                if self.paused:
                    await asyncio.sleep(0.2)
                    continue
                now = loop.time()
                if now - last_recover > recover_interval:
                    recovered = self.container.jobs.recover_expired(settings.job_retry_limit)
                    if recovered["recovered"] or recovered["dead"]:
                        logger.info(
                            "Leases recuperados", extra={"extra_data": recovered}
                        )
                        await self.container.events.publish(
                            "job", {"kind": "recovered", **recovered}
                        )
                    last_recover = now
                reason = self.container.resources.backpressure_reason()
                if reason:
                    await asyncio.sleep(2.0)
                    continue
                job = self.container.jobs.claim_next(self.owner, settings.job_lease_seconds)
                if job is None:
                    await asyncio.sleep(settings.worker_poll_seconds)
                    continue
                await self._execute(job)
            except asyncio.CancelledError:
                break
            except Exception as exc:  # pragma: no cover - salvaguarda del loop
                self.last_error = self.container.db.sanitized_error(exc)
                logger.error("Error en loop de worker: %s", self.last_error)
                await asyncio.sleep(1.0)

    async def _execute(self, job: dict[str, Any]) -> None:
        job_id = job["id"]
        doc_id = job.get("doc_id")
        lease = self.container.settings.job_lease_seconds
        heartbeat = asyncio.create_task(self._heartbeat(job_id, lease))
        await self.container.events.publish(
            "job", {"kind": "started", "job_id": job_id, "doc_id": doc_id}
        )
        try:
            result = await self.runner.run(job_id)
            self.container.jobs.complete(job_id, result)
            self.processed += 1
            await self.container.events.publish(
                "job", {"kind": "completed", "job_id": job_id, "doc_id": doc_id}
            )
        except JobCancelled:
            self.container.jobs.mark_cancelled(job_id)
            if doc_id:
                self.container.documents.update(doc_id, status="CANCELLED")
            await self.container.events.publish(
                "job", {"kind": "cancelled", "job_id": job_id, "doc_id": doc_id}
            )
        except Exception as exc:
            error = self.container.db.sanitized_error(exc)
            status = self.container.jobs.fail(job_id, error)
            if doc_id:
                if status == "dead":
                    self.container.documents.update(doc_id, status="ERROR", error=error)
                else:
                    self.container.documents.update(doc_id, status="QUEUED", error=error)
            self.container.audit.log(
                "job_failed", target=job_id, details={"doc_id": doc_id, "status": status}
            )
            await self.container.events.publish(
                "job",
                {
                    "kind": "failed",
                    "job_id": job_id,
                    "doc_id": doc_id,
                    "error": error,
                    "retry_state": status,
                },
            )
            logger.warning(
                "Job fallido", extra={"extra_data": {"job_id": job_id, "error": error}}
            )
        finally:
            heartbeat.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await heartbeat

    async def _heartbeat(self, job_id: str, lease: int) -> None:
        interval = max(1.0, lease / 3)
        while True:
            await asyncio.sleep(interval)
            try:
                alive = self.container.jobs.heartbeat(job_id, self.owner, lease)
                if not alive:
                    return
            except Exception:  # pragma: no cover
                return
