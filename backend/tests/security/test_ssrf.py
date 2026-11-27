from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.llm.ollama import OllamaClient
from tests.conftest import make_settings


def test_settings_rejects_external_ollama() -> None:
    with pytest.raises(ValidationError):
        make_settings(Path("/tmp"), OLLAMA_BASE_URL="http://169.254.169.254:11434")
    with pytest.raises(ValidationError):
        make_settings(Path("/tmp"), OLLAMA_BASE_URL="https://api.openai.com")


@pytest.mark.asyncio
async def test_client_only_accepts_loopback(settings) -> None:
    client = OllamaClient(settings)
    assert client.settings.ollama_base_url.startswith("http://127.0.0.1")
    await client.close()


def test_no_url_fetch_endpoints(client: TestClient) -> None:
    schema = client.get("/api/v1/openapi.json").json()
    suspicious = []
    for path, methods in schema["paths"].items():
        for method, spec in methods.items():
            if method.upper() not in {"GET", "POST", "PATCH", "DELETE"}:
                continue
            parameters = [param.get("name", "") for param in spec.get("parameters", [])]
            if any("url" in name.lower() and name.lower() != "curl" for name in parameters):
                suspicious.append((path, method))
    assert suspicious == []


def test_upload_ignores_url_fields(worker_client: TestClient, fixtures: dict[str, Path]) -> None:
    with fixtures["txt"].open("rb") as handle:
        response = worker_client.post(
            "/api/v1/ingestion/upload",
            files={"file": ("sample.txt", handle, "text/plain")},
            data={"url": "http://169.254.169.254/latest/meta-data/"},
        )
    assert response.status_code == 201
    metadata = response.json()["document"]["metadata"]
    assert "url" not in metadata


@pytest.mark.asyncio
async def test_concurrent_same_upload_creates_one_document(
    worker_client: TestClient, fixtures: dict[str, Path]
) -> None:
    container = worker_client.app.state.container
    payload = fixtures["txt"].read_bytes()

    async def upload_once() -> dict:
        import io

        return await container.ingestion.ingest_upload(io.BytesIO(payload), "race.txt")

    first, second = await asyncio.gather(upload_once(), upload_once())
    ids = {first["document"]["id"], second["document"]["id"]}
    assert len(ids) == 1
    assert first["duplicate"] or second["duplicate"]
    assert container.documents.stats()["total"] == 1


def test_admin_endpoints_require_token_under_config(tmp_path: Path) -> None:
    from app.main import create_app

    settings = make_settings(
        tmp_path, AUTORAG_API_TOKEN="token-fuerte", WORKER_ENABLED=False
    )
    app = create_app(settings)
    with TestClient(app) as client:
        assert client.delete("/api/v1/documents/doc_x").status_code == 401
        assert client.post("/api/v1/maintenance/reconcile").status_code == 401
        assert client.get("/api/v1/system/info").status_code == 200
