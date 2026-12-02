"""Vigilancia del inbox con watchdog y debounce."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from app.core.container import ServiceContainer
from app.core.security import ALLOWED_EXTENSIONS

logger = logging.getLogger(__name__)


class _Handler(FileSystemEventHandler):
    def __init__(self, loop: asyncio.AbstractEventLoop, event: asyncio.Event) -> None:
        self.loop = loop
        self.event = event

    def _notify(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        path = Path(str(event.src_path))
        if path.name.startswith("."):
            return
        if path.suffix.lower() not in ALLOWED_EXTENSIONS:
            return
        self.loop.call_soon_threadsafe(self.event.set)

    def on_created(self, event: FileSystemEvent) -> None:
        self._notify(event)

    def on_moved(self, event: FileSystemEvent) -> None:
        self._notify(event)

    def on_modified(self, event: FileSystemEvent) -> None:
        self._notify(event)


class InboxWatcher:
    def __init__(self, container: ServiceContainer) -> None:
        self.container = container
        self.running = False
        self._observer: Observer | None = None  # type: ignore[valid-type]
        self._task: asyncio.Task[None] | None = None
        self._event: asyncio.Event | None = None

    async def start(self) -> None:
        if self.running:
            return
        inbox = self.container.settings.inbox_path
        inbox.mkdir(parents=True, exist_ok=True)
        self._event = asyncio.Event()
        loop = asyncio.get_running_loop()
        self._observer = Observer()
        self._observer.schedule(_Handler(loop, self._event), str(inbox), recursive=False)
        self._observer.start()
        self.running = True
        self._task = asyncio.create_task(self._run(), name="autorag-inbox-watcher")
        logger.info("Watcher de inbox iniciado", extra={"extra_data": {"path": str(inbox)}})

    async def _run(self) -> None:
        assert self._event is not None
        first_scan = True
        while self.running:
            try:
                if first_scan:
                    first_scan = False
                else:
                    await self._event.wait()
                    self._event.clear()
                    await asyncio.sleep(1.5)
                result = await self.container.ingestion.scan_inbox()
                if result["queued"] or result["duplicates"] or result["errors"]:
                    logger.info("Escaneo de inbox", extra={"extra_data": result})
                    await self.container.events.publish("ingestion", {"kind": "inbox", **result})
            except asyncio.CancelledError:
                break
            except Exception as exc:  # pragma: no cover
                logger.error("Error en watcher: %s", self.container.db.sanitized_error(exc))
                await asyncio.sleep(3.0)

    async def stop(self) -> None:
        self.running = False
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        if self._observer is not None:
            self._observer.stop()
            self._observer.join(timeout=2)
            self._observer = None
        logger.info("Watcher detenido")
