"""Paridad de integridad de citas entre consulta normal y streaming SSE.

Un marcador ``CIT`` fabricado por el modelo no puede sobrevivir en la respuesta
en ninguna de las dos rutas, y ambas deben seleccionar exactamente las mismas
citas verificadas y reportar los mismos identificadores inválidos.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import upload_fixture, wait_for_status

QUESTION = "¿Qué es la recuperación híbrida?"
MODEL_OUTPUT = "La recuperación combina BM25 [CIT-999] y vectores [CIT-001]."


class FakeOllama:
    """Cliente local simulado: devuelve el mismo texto por chat y por streaming."""

    def __init__(self) -> None:
        self.closed = False

    async def health(self, force: bool = False, fast: bool = True) -> Any:
        return SimpleNamespace(available=True, models=[SimpleNamespace(name="fake-local")])

    async def chat(self, messages: list[dict[str, Any]], **kwargs: Any) -> Any:
        return SimpleNamespace(content=MODEL_OUTPUT, model="fake-local")

    async def chat_stream(self, messages: list[dict[str, Any]]) -> Any:
        tokens = ("La recuperación combina BM25 ", "[CIT-999]", " y vectores ", "[CIT-001]", ".")
        for token in tokens:
            yield token

    async def close(self) -> None:
        self.closed = True


async def test_normal_and_stream_reject_fabricated_markers(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    upload = upload_fixture(worker_client, fixtures["txt"])
    assert upload.status_code in (200, 201)
    wait_for_status(worker_client, upload.json()["document"]["id"], timeout=120)
    container = worker_client.app.state.container
    container.llm = FakeOllama()

    answer = await container.rag.query(QUESTION, mode="HYBRID")
    streamed: list[dict[str, Any]] = []
    async for event in container.rag.stream(QUESTION, mode="HYBRID"):
        streamed.append(event)
    done = next(event["data"] for event in streamed if event["event"] == "done")

    for text in (answer.answer, done["answer"]):
        assert "CIT-999" not in text
        assert "cita no verificada" in text
        assert "CIT-001" in text

    valid_ids = [citation.citation_id for citation in answer.citations]
    assert "CIT-999" not in valid_ids
    assert valid_ids and set(valid_ids) == {"CIT-001"}
    stream_citations = next(
        event["data"]["items"] for event in streamed if event["event"] == "citations"
    )
    assert [item["citation_id"] for item in stream_citations] == valid_ids
    assert done["invalid_citations"] == ["CIT-999"]
    assert answer.claims and answer.claim_summary["total"] >= 1
    assert done["claims"] == answer.claims
    assert done["claim_summary"] == answer.claim_summary
    assert answer.agents["engine"] == "deterministic-supervisor-v1"
    assert [
        (step["agent"], step["status"], step["detail"])
        for step in done["agents"]["steps"]
    ] == [
        (step["agent"], step["status"], step["detail"])
        for step in answer.agents["steps"]
    ]
    assert answer.agents["security_failed"] is False
    audit = next(
        step for step in answer.agents["steps"] if step["agent"] == "CITATION_AUDITOR"
    )
    assert audit["status"] == "WARN"


async def test_stream_persists_invalid_citations_meta(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    upload = upload_fixture(worker_client, fixtures["txt"])
    wait_for_status(worker_client, upload.json()["document"]["id"], timeout=120)
    container = worker_client.app.state.container
    container.llm = FakeOllama()

    streamed = [event async for event in container.rag.stream(QUESTION, mode="HYBRID")]
    done = next(event["data"] for event in streamed if event["event"] == "done")
    message = container.chat.get_message(done["message_id"])
    assert message["meta"]["invalid_citations"] == ["CIT-999"]
    assert [c["citation_id"] for c in message["citations"]] == ["CIT-001"]
    assert "CIT-999" not in message["content"]
