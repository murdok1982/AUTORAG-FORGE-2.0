from __future__ import annotations

import asyncio

import pytest

from app.core.events import EventBus


@pytest.mark.asyncio
async def test_publish_without_subscribers_is_noop() -> None:
    bus = EventBus()
    await bus.publish("system", {"ok": True})
    assert bus.subscriber_count == 0


@pytest.mark.asyncio
async def test_subscribe_receives_and_unsubscribes() -> None:
    bus = EventBus()
    async with bus.subscribe() as queue:
        assert bus.subscriber_count == 1
        await bus.publish("ingestion", {"queued": 2})
        event = await asyncio.wait_for(queue.get(), timeout=1)
        assert event["type"] == "ingestion"
        assert event["data"]["queued"] == 2
        assert event["ts"]
    assert bus.subscriber_count == 0


@pytest.mark.asyncio
async def test_full_queue_drops_events_without_raising() -> None:
    bus = EventBus(max_queue=1)
    async with bus.subscribe() as queue:
        await bus.publish("a", {"n": 1})
        await bus.publish("b", {"n": 2})
        first = queue.get_nowait()
        assert first["type"] == "a"
        assert queue.empty()


@pytest.mark.asyncio
async def test_multiple_subscribers_receive_same_event() -> None:
    bus = EventBus()
    async with bus.subscribe() as first, bus.subscribe() as second:
        await bus.publish("graph", {"nodes": 3})
        event_a = await asyncio.wait_for(first.get(), timeout=1)
        event_b = await asyncio.wait_for(second.get(), timeout=1)
        assert event_a["data"] == event_b["data"] == {"nodes": 3}
