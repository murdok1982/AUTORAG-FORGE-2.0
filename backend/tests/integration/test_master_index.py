from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import upload_fixture, wait_for_status


def test_summaries_glossary_and_topics(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    response = upload_fixture(worker_client, fixtures["docx"])
    doc_id = response.json()["document"]["id"]
    wait_for_status(worker_client, doc_id, timeout=120)
    detail = worker_client.get(f"/api/v1/documents/{doc_id}").json()
    summaries = detail["summaries"]
    kinds = {summary["kind"] for summary in summaries}
    assert "executive" in kinds
    assert "chapter" in kinds
    for summary in summaries:
        assert summary["content"]
        assert summary["model"]
        assert summary["chapter_title"] is not None or summary["kind"] == "executive"
    executive = next(summary for summary in summaries if summary["kind"] == "executive")
    assert executive["sources"]
    assert detail["glossary"]
    assert detail["document"]["summary"]
    topics = worker_client.get("/api/v1/master-index").json()
    assert topics["topics_total"] > 0
    assert topics["taxonomy"]


def test_master_index_topic_detail(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    upload = upload_fixture(worker_client, fixtures["pdf"])
    doc_id = upload.json()["document"]["id"]
    wait_for_status(worker_client, doc_id, timeout=120)
    index = worker_client.get("/api/v1/master-index").json()
    topic = index["taxonomy"][0]
    detail = worker_client.get(f"/api/v1/master-index/topics/{topic['id']}").json()
    assert detail["topic"]["id"] == topic["id"]
    assert any(document["id"] == doc_id for document in detail["documents"])
    assert "entities" in detail


def test_master_index_unknown_topic(worker_client: TestClient) -> None:
    response = worker_client.get("/api/v1/master-index/topics/top_missing")
    assert response.status_code == 404
