from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.container import ServiceContainer
from app.core.errors import NotFoundError, ValidationError
from app.db.repositories.memory import record_feedback


def test_memory_requires_provenance(container: ServiceContainer) -> None:
    with pytest.raises(ValidationError):
        container.memory.remember("query", "texto", provenance={})
    with pytest.raises(ValidationError):
        container.memory.remember("unknown", "texto", provenance={"source": "test"})
    with pytest.raises(ValidationError):
        container.memory.remember("query", "  ", provenance={"source": "test"})


def test_memory_search_and_touch(container: ServiceContainer) -> None:
    memory = container.memory.remember(
        "query",
        "recuperación híbrida con RRF",
        provenance={"source": "test", "doc_id": "doc_1"},
        query="recuperación híbrida",
    )
    assert container.memory.search("híbrida")[0]["id"] == memory["id"]
    assert container.memory.search("inexistente") == []
    touched = container.memory.touch(memory["id"])
    assert touched["uses"] == 1
    events = [event["action"] for event in container.memory.events(memory["id"])]
    assert events == ["used", "created"]


def test_memory_expiry_hides_entries(container: ServiceContainer) -> None:
    memory = container.memory.remember(
        "query", "consulta caducada", provenance={"source": "test"}, ttl_seconds=60
    )
    with container.db.transaction() as conn:
        past = (datetime.now(UTC) - timedelta(seconds=5)).isoformat()
        conn.execute("UPDATE knowledge_memory SET ttl_at=? WHERE id=?", (past, memory["id"]))
    assert container.memory.search("caducada") == []
    assert container.memory.expire() == 1
    assert container.memory.get(memory["id"])["status"] == "expired"


def test_memory_forget_is_audited(container: ServiceContainer) -> None:
    memory = container.memory.remember(
        "document", "resumen de memoria", provenance={"source": "test"}
    )
    forgotten = container.memory.forget(memory["id"], reason="prueba")
    assert forgotten["status"] == "deleted"
    actions = [event["action"] for event in container.memory.events(memory["id"])]
    assert "forgotten" in actions
    assert container.memory.search("resumen") == []


def test_memory_get_missing(container: ServiceContainer) -> None:
    with pytest.raises(NotFoundError):
        container.memory.get("mem_missing")


def test_feedback_records_provenance(container: ServiceContainer) -> None:
    memory = record_feedback(
        container.memory,
        question="¿Qué es RRF?",
        doc_ids=["doc_1"],
        helpful=True,
        note="útil",
    )
    assert memory["kind"] == "retrieval_feedback"
    assert memory["provenance"]["source"] == "user_feedback"
    assert memory["provenance"]["helpful"] is True


def test_query_memory_is_recorded_by_rag(client: TestClient) -> None:
    response = client.post(
        "/api/v1/chat/query", json={"question": "¿Qué es la recuperación híbrida?"}
    )
    assert response.status_code == 200
    body = response.json()
    memories = client.get("/api/v1/memory", params={"kind": "query"}).json()["items"]
    recorded = next(
        item
        for item in memories
        if item["provenance"].get("message_id") == body["message_id"]
    )
    assert recorded["provenance"]["source"] == "rag_query"
    assert recorded["content"] == "¿Qué es la recuperación híbrida?"
    assert recorded["provenance"]["intent"] == "FACTUAL"


def test_memory_api_crud_and_ttl(client: TestClient) -> None:
    created = client.post(
        "/api/v1/memory",
        json={
            "kind": "research",
            "content": "línea de investigación sobre RRF",
            "provenance": {"source": "manual", "note": "prueba"},
            "ttl_seconds": 3600,
        },
    )
    assert created.status_code == 200, created.text
    memory_id = created.json()["memory"]["id"]
    detail = client.get(f"/api/v1/memory/{memory_id}").json()
    assert detail["memory"]["id"] == memory_id
    assert detail["events"][0]["action"] == "created"
    found = client.get("/api/v1/memory", params={"q": "RRF"}).json()
    assert any(item["id"] == memory_id for item in found["items"])
    deleted = client.delete(f"/api/v1/memory/{memory_id}")
    assert deleted.status_code == 200
    assert deleted.json()["memory"]["status"] == "deleted"


def test_memory_api_rejects_missing_provenance(client: TestClient) -> None:
    response = client.post(
        "/api/v1/memory",
        json={"kind": "query", "content": "texto", "provenance": {}},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_memory_stats_and_expire_endpoint(client: TestClient) -> None:
    stats = client.get("/api/v1/memory").json()["stats"]
    assert "by_kind" in stats
    expired = client.post("/api/v1/memory/expire")
    assert expired.status_code == 200
    assert expired.json()["expired"] >= 0
