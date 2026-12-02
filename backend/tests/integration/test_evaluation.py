from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import upload_fixture, wait_for_status


def _ready_pdf(client: TestClient, fixtures: dict[str, Path]) -> str:
    response = upload_fixture(client, fixtures["pdf"])
    doc_id = response.json()["document"]["id"]
    wait_for_status(client, doc_id, timeout=120)
    return doc_id


def test_benchmark_reproducible_and_comparable(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    doc_id = _ready_pdf(worker_client, fixtures)
    synthetic = worker_client.post(
        "/api/v1/evaluation/synthetic", json={"doc_id": doc_id, "limit": 5}
    )
    assert synthetic.status_code == 200
    dataset = synthetic.json()["items"]
    assert dataset
    payload = {
        "name": "benchmark-pdf-v1",
        "dataset": dataset,
        "top_k": 5,
        "generate_answers": True,
    }
    first = worker_client.post("/api/v1/evaluation/run", json=payload)
    assert first.status_code == 200, first.text
    first_body = first.json()
    assert first_body["status"] == "completed"
    assert first_body["metrics"]["queries"] == len(dataset)
    assert first_body["metrics"]["recall_at_k"] == 1.0
    assert "citation_accuracy" in first_body["metrics"]
    assert "claim_support_rate" in first_body["metrics"]
    assert "claim_unsupported_rate" in first_body["metrics"]
    assert first_body["metrics"]["claim_support_rate"] > 0
    assert first_body["results"][0]["claims"][0]["status"] == "LEVEL3_SUPPORTED"
    assert first_body["results"][0]["citations"]
    assert first_body["results"][0]["claims"]

    second = worker_client.post(
        "/api/v1/evaluation/run",
        json={**payload, "name": "benchmark-pdf-v2", "generate_answers": False},
    )
    assert second.status_code == 200
    second_body = second.json()
    comparison = worker_client.get(
        "/api/v1/evaluation/compare",
        params={"first": first_body["id"], "second": second_body["id"]},
    )
    assert comparison.status_code == 200
    delta = comparison.json()["delta"]
    assert delta["recall_at_k"] == 0.0
    listing = worker_client.get("/api/v1/evaluation").json()
    assert len(listing["items"]) >= 2


def test_evaluation_rejects_unknown_chunks(worker_client: TestClient) -> None:
    response = worker_client.post(
        "/api/v1/evaluation/run",
        json={
            "name": "invalid",
            "dataset": [{"query": "prueba", "relevant_chunk_ids": ["chk_inexistente"]}],
            "top_k": 5,
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
