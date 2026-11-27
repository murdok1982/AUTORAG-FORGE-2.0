"""Fixtures de pruebas: almacenamiento temporal aislado y app real."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.core.container import ServiceContainer
from app.main import create_app

# Puerto cerrado para que la detección de Ollama falle rápido sin tocar la red.
OLLAMA_UNREACHABLE = "http://127.0.0.1:9"


def make_settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "AUTORAG_STORAGE_DIR": str(tmp_path / "storage"),
        "AUTORAG_INBOX_DIR": str(tmp_path / "inbox"),
        "OLLAMA_BASE_URL": OLLAMA_UNREACHABLE,
        "OLLAMA_CONNECT_TIMEOUT_SECONDS": 0.05,
        "OLLAMA_MAX_RETRIES": 0,
        "MAX_CONCURRENT_JOBS": 1,
        "WORKER_POLL_SECONDS": 0.02,
        "WORKER_ENABLED": False,
        "WATCHER_ENABLED": False,
        "AUTORAG_RATE_LIMIT_PER_MINUTE": 1000,
        "LOG_LEVEL": "WARNING",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
def container(settings: Settings) -> Iterator[ServiceContainer]:
    instance = ServiceContainer(settings)
    yield instance


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def storage(tmp_path: Path) -> Path:
    path = tmp_path / "storage"
    path.mkdir(parents=True, exist_ok=True)
    return path
