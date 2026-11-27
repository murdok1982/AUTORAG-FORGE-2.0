"""WebSocket de eventos del sistema."""

from __future__ import annotations

import asyncio
import contextlib

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()


@router.websocket("/ws")
async def websocket_events(websocket: WebSocket) -> None:
    await websocket.accept()
    container = websocket.app.state.container
    try:
        health = await container.health()
        await websocket.send_json({"type": "hello", "data": {"status": health["status"]}})
        async with container.events.subscribe() as queue:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=25.0)
                except TimeoutError:
                    await websocket.send_json({"type": "ping", "data": {}})
                    continue
                await websocket.send_json(event)
    except (WebSocketDisconnect, RuntimeError):
        return
    except Exception:
        with contextlib.suppress(RuntimeError):
            await websocket.close(code=1011)
