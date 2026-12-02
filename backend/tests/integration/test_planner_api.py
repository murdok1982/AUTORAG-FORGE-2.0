"""El plan de recuperación es visible y coherente en la respuesta real."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_query_exposes_retrieval_plan(client: TestClient) -> None:
    response = client.post(
        "/api/v1/chat/query", json={"question": "¿Qué es la recuperación híbrida?"}
    )
    assert response.status_code == 200
    plan = response.json()["retrieval"]["plan"]
    assert plan["engine"] == "heuristic-planner-v1"
    assert plan["profile"]["intent"] == "FACTUAL"
    assert plan["profile"]["complexity"] == "SIMPLE"
    assert plan["steps"]["rerank"] is False
    assert plan["reasons"]


def test_relational_query_requests_graph_expansion(client: TestClient) -> None:
    response = client.post(
        "/api/v1/chat/query",
        json={"question": "¿Qué relación existe entre las entidades del grafo?"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["retrieval"]["plan"]["profile"]["intent"] == "RELATIONAL"
    assert body["retrieval"]["plan"]["steps"]["graph_expansion"] is True


def test_stream_exposes_same_plan(client: TestClient) -> None:
    import json

    events: list[tuple[str, dict]] = []
    event_name = None
    with client.stream(
        "POST",
        "/api/v1/chat/stream",
        json={"question": "¿Qué es la recuperación híbrida?"},
    ) as response:
        for line in response.iter_lines():
            if line.startswith("event: "):
                event_name = line.removeprefix("event: ").strip()
            elif line.startswith("data: ") and event_name:
                events.append((event_name, json.loads(line.removeprefix("data: "))))
                event_name = None
    retrieval = next(data for name, data in events if name == "retrieval")
    assert retrieval["plan"]["engine"] == "heuristic-planner-v1"
