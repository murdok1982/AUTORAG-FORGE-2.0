from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import upload_fixture, wait_for_status


def test_sse_stream_contract(worker_client: TestClient, fixtures: dict[str, Path]) -> None:
    upload = upload_fixture(worker_client, fixtures["txt"])
    wait_for_status(worker_client, upload.json()["document"]["id"], timeout=120)
    events: list[tuple[str, dict]] = []
    with worker_client.stream(
        "POST",
        "/api/v1/chat/stream",
        json={"question": "¿Qué es la recuperación híbrida?", "mode": "HYBRID"},
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        event_name = None
        for line in response.iter_lines():
            if line.startswith("event: "):
                event_name = line.removeprefix("event: ").strip()
            elif line.startswith("data: ") and event_name:
                events.append((event_name, json.loads(line.removeprefix("data: "))))
                event_name = None
    names = [name for name, _ in events]
    assert "retrieval" in names
    assert "tokens" in names
    assert "citations" in names
    assert names[-1] == "done"
    retrieval = next(data for name, data in events if name == "retrieval")
    assert "coverage" in retrieval and "fused" in retrieval
    tokens = "".join(data["text"] for name, data in events if name == "tokens")
    assert tokens.strip()
    done = next(data for name, data in events if name == "done")
    assert done["message_id"].startswith("msg_")
    assert done["conversation_id"].startswith("conv_")
    assert done["answer"]
    assert "limitations" in done


def test_stream_invalid_body(worker_client: TestClient) -> None:
    response = worker_client.post("/api/v1/chat/stream", json={"question": ""})
    assert response.status_code == 422
