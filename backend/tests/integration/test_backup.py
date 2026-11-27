from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import upload_fixture, wait_for_status


def test_backup_manifest_and_verification(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    upload = upload_fixture(worker_client, fixtures["pdf"])
    doc_id = upload.json()["document"]["id"]
    wait_for_status(worker_client, doc_id, timeout=120)
    response = worker_client.post("/api/v1/maintenance/backup", json={"verify": True})
    assert response.status_code == 200, response.text
    manifest = response.json()
    assert manifest["sqlite_integrity"] == "ok"
    assert manifest["qdrant_snapshot"] is True
    assert manifest["counts"]["documents"] == 1
    assert manifest["counts"]["chunks"] > 0
    assert manifest["files"]
    assert manifest["total_bytes"] > 0
    assert manifest["verification"]["valid"] is True
    listing = worker_client.get("/api/v1/maintenance/backups").json()
    assert any(item["backup_id"] == manifest["backup_id"] for item in listing["items"])
    detail = worker_client.get(
        f"/api/v1/maintenance/backups/{manifest['backup_id']}"
    ).json()
    assert detail["verification"]["valid"] is True


def test_restore_isolated_reproduces_data(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    upload = upload_fixture(worker_client, fixtures["docx"])
    wait_for_status(worker_client, upload.json()["document"]["id"], timeout=120)
    manifest = worker_client.post(
        "/api/v1/maintenance/backup", json={"verify": False}
    ).json()
    response = worker_client.post(
        "/api/v1/maintenance/restore",
        json={"backup_id": manifest["backup_id"], "target_dir": "restore-check"},
    )
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["verified"] is True
    assert report["sqlite_integrity"] == "ok"
    assert report["documents"] == manifest["counts"]["documents"]
    assert report["chunks"] == manifest["counts"]["chunks"]
    assert report["vector_points"] > 0
    target = Path(report["target_dir"])
    assert target.is_dir()
    assert (target / "app.db").is_file()
    assert (target / "restore-report.json").is_file()
    assert "restore" in target.parts
    assert worker_client.get("/api/v1/documents").json()["total"] == 1


def test_restore_rejects_traversal_target(worker_client: TestClient) -> None:
    response = worker_client.post(
        "/api/v1/maintenance/restore",
        json={"backup_id": "whatever", "target_dir": "../escape"},
    )
    assert response.status_code == 422


def test_integrity_and_reindex(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    upload = upload_fixture(worker_client, fixtures["txt"])
    doc_id = upload.json()["document"]["id"]
    wait_for_status(worker_client, doc_id, timeout=120)
    integrity = worker_client.get("/api/v1/maintenance/integrity").json()
    assert integrity["database"] == "ok"
    assert integrity["consistent"] is True
    reindex = worker_client.post(
        "/api/v1/maintenance/reindex", json={"doc_id": doc_id}
    )
    assert reindex.status_code == 200, reindex.text
    body = reindex.json()
    assert body["documents"] == 1
    assert body["vectors"] > 0
    assert body["outbox"]["pending_total"] == 0
    integrity = worker_client.get("/api/v1/maintenance/integrity").json()
    assert integrity["consistent"] is True


def test_backup_detects_tampered_file(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    upload = upload_fixture(worker_client, fixtures["txt"])
    wait_for_status(worker_client, upload.json()["document"]["id"], timeout=120)
    manifest = worker_client.post(
        "/api/v1/maintenance/backup", json={"verify": False}
    ).json()
    container = worker_client.app.state.container
    target = container.settings.backups_path / manifest["backup_id"] / "config.json"
    target.write_text("{}", encoding="utf-8")
    verification = worker_client.get(
        f"/api/v1/maintenance/backups/{manifest['backup_id']}"
    ).json()["verification"]
    assert verification["valid"] is False
    assert any("config.json" in problem for problem in verification["problems"])
