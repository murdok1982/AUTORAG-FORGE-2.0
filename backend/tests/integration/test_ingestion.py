from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import upload_fixture, wait_for_status


def test_upload_txt_pipeline_ready(worker_client: TestClient, fixtures: dict[str, Path]) -> None:
    response = upload_fixture(worker_client, fixtures["txt"])
    assert response.status_code == 201, response.text
    payload = response.json()
    doc_id = payload["document"]["id"]
    assert payload["duplicate"] is False
    doc = wait_for_status(worker_client, doc_id)
    assert doc["status"] == "READY"
    assert doc["page_count"] >= 1
    detail = worker_client.get(f"/api/v1/documents/{doc_id}").json()
    assert detail["counts"]["chunks"] > 0
    assert detail["document"]["summary"]
    assert detail["document"]["embedding_version"]
    chunks = worker_client.get(f"/api/v1/documents/{doc_id}/chunks").json()
    assert chunks["total"] == detail["counts"]["chunks"]
    content = worker_client.get(f"/api/v1/documents/{doc_id}/content?page=1").json()
    assert content["content"]
    job_id = payload["job"]["id"]
    job = worker_client.get(f"/api/v1/jobs/{job_id}").json()
    assert job["status"] == "completed"
    assert len(job["stages"]) == 9
    assert all(stage["status"] == "done" for stage in job["stages"])


def test_duplicate_detection(worker_client: TestClient, fixtures: dict[str, Path]) -> None:
    first = upload_fixture(worker_client, fixtures["md"])
    assert first.status_code == 201
    wait_for_status(worker_client, first.json()["document"]["id"])
    second = upload_fixture(worker_client, fixtures["md"], filename="copy.md")
    assert second.status_code == 200
    assert second.json()["duplicate"] is True
    assert second.json()["document"]["id"] == first.json()["document"]["id"]
    listing = worker_client.get("/api/v1/documents").json()
    titles = [item["title"] for item in listing["items"]]
    assert len(titles) == len(set(titles))


def test_reprocess_document(worker_client: TestClient, fixtures: dict[str, Path]) -> None:
    upload = upload_fixture(worker_client, fixtures["docx"])
    doc_id = upload.json()["document"]["id"]
    wait_for_status(worker_client, doc_id)
    response = worker_client.post(f"/api/v1/ingestion/{doc_id}/reprocess")
    assert response.status_code == 200
    job_id = response.json()["job"]["id"]
    doc = wait_for_status(worker_client, doc_id)
    assert doc["status"] == "READY"
    job = worker_client.get(f"/api/v1/jobs/{job_id}").json()
    assert job["status"] == "completed"


def test_document_export_dossier(worker_client: TestClient, fixtures: dict[str, Path]) -> None:
    upload = upload_fixture(worker_client, fixtures["txt"])
    doc_id = upload.json()["document"]["id"]
    wait_for_status(worker_client, doc_id)
    response = worker_client.get(f"/api/v1/documents/{doc_id}/export")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert "# " in response.text
    assert "Resumen ejecutivo" in response.text


def test_jobs_stats_and_events(worker_client: TestClient, fixtures: dict[str, Path]) -> None:
    upload = upload_fixture(worker_client, fixtures["txt"])
    wait_for_status(worker_client, upload.json()["document"]["id"])
    stats = worker_client.get("/api/v1/jobs/stats").json()
    assert stats["total"] >= 1
    events = worker_client.get("/api/v1/ingestion/events").json()
    assert events["items"]
    assert any(event["stage"] == "VALIDATE" for event in events["items"])


def test_missing_document_404(worker_client: TestClient) -> None:
    response = worker_client.get("/api/v1/documents/doc_inexistente")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
