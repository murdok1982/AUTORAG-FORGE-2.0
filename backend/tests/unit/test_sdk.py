from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from app.core.net import UnsafeEndpointError
from app.sdk import AutoRAGClient, AutoRAGError


def make_client(handler, token: str | None = None) -> AutoRAGClient:
    return AutoRAGClient(
        "http://127.0.0.1:8000",
        api_token=token,
        transport=httpx.MockTransport(handler),
    )


def test_client_rejects_non_loopback_and_paths() -> None:
    with pytest.raises(UnsafeEndpointError):
        AutoRAGClient("http://192.168.1.10:8000")
    with pytest.raises(UnsafeEndpointError):
        AutoRAGClient("http://127.0.0.1:8000/admin")
    with pytest.raises(UnsafeEndpointError):
        AutoRAGClient("http://127.0.0.1.evil.com:8000")


def test_health_sends_token_and_parses_json() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["token"] = request.headers.get("X-API-Token", "")
        return httpx.Response(200, json={"status": "degraded"})

    client = make_client(handler, token="secret")
    try:
        assert client.health() == {"status": "degraded"}
        assert seen["token"] == "secret"
    finally:
        client.close()


def test_error_envelope_becomes_exception() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            404,
            json={"error": {"code": "NOT_FOUND", "message": "Documento no encontrado"}},
        )

    client = make_client(handler)
    with pytest.raises(AutoRAGError) as exc:
        client.document("doc_missing")
    assert exc.value.code == "NOT_FOUND"
    assert exc.value.status_code == 404
    client.close()


def test_query_builds_typed_result() -> None:
    payload = {
        "answer": "La recuperación combina BM25 y vectores [CIT-001].",
        "answer_engine": "extractive_fallback",
        "model": "extractive-v1",
        "citations": [{"citation_id": "CIT-001", "doc_title": "Manual"}],
        "claims": [{"claim_id": "clm_1", "status": "LEVEL3_SUPPORTED"}],
        "claim_summary": {"total": 1, "supported": 1},
        "retrieval": {"plan": {"engine": "heuristic-planner-v1"}},
        "limitations": ["Modo extractivo"],
        "message_id": "msg_1",
        "conversation_id": "conv_1",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["question"] == "¿Qué es RRF?"
        return httpx.Response(200, json=payload)

    client = make_client(handler)
    result = client.query("¿Qué es RRF?")
    assert result.answer.startswith("La recuperación")
    assert result.citations[0]["citation_id"] == "CIT-001"
    assert result.claims[0]["status"] == "LEVEL3_SUPPORTED"
    assert result.claim_summary["supported"] == 1
    assert result.message_id == "msg_1"
    client.close()


def test_query_stream_parses_sse_events() -> None:
    stream = (
        'event: retrieval\ndata: {"coverage": 0.5}\n\n'
        'event: citations\ndata: {"items": []}\n\n'
        'event: done\ndata: {"answer": "ok", "message_id": "msg_2"}\n\n'
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=stream.encode(),
            headers={"content-type": "text/event-stream"},
        )

    client = make_client(handler)
    events = list(client.query_stream("¿Qué es RRF?"))
    assert [name for name, _ in events] == ["retrieval", "citations", "done"]
    assert events[-1][1]["answer"] == "ok"
    client.close()


def test_upload_sends_multipart(tmp_path: Path) -> None:
    path = tmp_path / "manual.txt"
    path.write_text("texto de prueba", encoding="utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["content-type"].startswith("multipart/form-data")
        return httpx.Response(200, json={"document": {"id": "doc_1"}, "duplicate": False})

    client = make_client(handler)
    assert client.upload(path)["document"]["id"] == "doc_1"
    client.close()
