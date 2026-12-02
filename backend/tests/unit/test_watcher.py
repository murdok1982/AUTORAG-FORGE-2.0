from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.container import ServiceContainer
from app.pipeline.watcher import InboxWatcher, _Handler


def _event(path: str, *, directory: bool = False) -> SimpleNamespace:
    return SimpleNamespace(is_directory=directory, src_path=path)


@pytest.mark.parametrize(
    "name",
    [
        "manual.pdf",
        "libro.epub",
        "informe.docx",
        "notas.txt",
        "guia.md",
        "datos.xlsx",
        "charla.pptx",
    ],
)
def test_handler_notifies_supported_formats(name: str) -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        signal = asyncio.Event()
        handler = _Handler(loop, signal)
        handler.on_created(_event(f"/inbox/{name}"))
        await asyncio.sleep(0)
        assert signal.is_set()

    asyncio.run(scenario())


def test_handler_ignores_directories_hidden_and_unknown() -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        signal = asyncio.Event()
        handler = _Handler(loop, signal)
        handler.on_created(_event("/inbox/sub", directory=True))
        handler.on_created(_event("/inbox/.oculto.pdf"))
        handler.on_created(_event("/inbox/ejecutable.sh"))
        await asyncio.sleep(0)
        assert not signal.is_set()

    asyncio.run(scenario())


def test_moved_and_modified_also_notify() -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        signal = asyncio.Event()
        handler = _Handler(loop, signal)
        handler.on_moved(_event("/inbox/datos.csv"))
        await asyncio.sleep(0)
        assert signal.is_set()
        signal.clear()
        handler.on_modified(_event("/inbox/datos.json"))
        await asyncio.sleep(0)
        assert signal.is_set()

    asyncio.run(scenario())


@pytest.mark.asyncio
async def test_watcher_start_and_stop(container: ServiceContainer) -> None:
    container.settings.inbox_path.mkdir(parents=True, exist_ok=True)
    calls: list[int] = []

    async def fake_scan() -> dict[str, int]:
        calls.append(1)
        return {"queued": 0, "duplicates": 0, "errors": 0}

    container.ingestion = SimpleNamespace(scan_inbox=fake_scan)  # type: ignore[assignment]
    watcher = InboxWatcher(container)
    await watcher.start()
    assert watcher.running is True
    await asyncio.sleep(0.05)
    await watcher.stop()
    assert watcher.running is False
    assert calls
    inbox = container.settings.inbox_path
    assert isinstance(inbox, Path)
