from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect


def test_websocket_hello_and_close(client: TestClient) -> None:
    with client.websocket_connect("/api/v1/ws") as websocket:
        hello = websocket.receive_json()
        assert hello["type"] == "hello"
        assert hello["data"]["status"] in {"ok", "degraded"}


def test_websocket_rejects_unknown_path(client: TestClient) -> None:
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect("/api/v1/ws-missing"),
    ):
        pass
