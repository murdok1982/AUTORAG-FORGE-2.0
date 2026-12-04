"""Fixtures de pruebas: almacenamiento temporal aislado y app real."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.core.container import ServiceContainer
from app.main import create_app

# Puerto cerrado para que la detección de Ollama falle rápido sin tocar la red.
OLLAMA_UNREACHABLE = "http://127.0.0.1:9"


def pytest_configure(config: pytest.Config) -> None:
    """Evita usar /tmp (tmpfs pequeño) para SQLite/Qdrant de pruebas.

    Prioriza ``AUTORAG_TEST_TMP`` y, por defecto, un directorio ext4 en
    ``~/.cache`` con espacio suficiente. El backpressure del sistema (disco
    libre < 1 GiB) es correcto, pero no debe hacer fallar la suite por un
    tmpfs compartido y casi lleno.
    """
    if getattr(config.option, "basetemp", None):
        return
    base = os.environ.get("AUTORAG_TEST_TMP") or str(
        Path.home() / ".cache" / "autorag-forge-tests"
    )
    Path(base).mkdir(parents=True, exist_ok=True)
    config.option.basetemp = base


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
        # La suite usa parsing en proceso; el sandbox tiene pruebas dedicadas.
        "parser_sandbox_enabled": False,
        "allow_unsafe_parser": True,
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


@pytest.fixture(scope="session")
def fixtures(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    from tests.fixtures.build import build_all

    directory = tmp_path_factory.mktemp("fixtures")
    generated = build_all(directory)
    # Evita volver a generar el PDF escaneado (6 MB) en cada sesión si ya existe.
    return generated


@pytest.fixture
def worker_settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path, WORKER_ENABLED=True, WATCHER_ENABLED=False)


@pytest.fixture
def worker_client(worker_settings: Settings) -> Iterator[TestClient]:
    app = create_app(worker_settings)
    with TestClient(app) as test_client:
        yield test_client


def wait_for_status(
    client: TestClient, doc_id: str, expected: str = "READY", timeout: float = 90.0
) -> dict:
    import time

    deadline = time.monotonic() + timeout
    last: dict = {}
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/documents/{doc_id}")
        if response.status_code == 200:
            last = response.json()["document"]
            if last["status"] == expected:
                return last
            if last["status"] in {"ERROR", "CANCELLED"} and expected != last["status"]:
                raise AssertionError(f"Documento en estado {last['status']}: {last.get('error')}")
        time.sleep(0.2)
    raise AssertionError(f"Timeout esperando {expected}; último estado: {last.get('status')}")


def upload_fixture(client: TestClient, path: Path, filename: str | None = None):
    with path.open("rb") as handle:
        return client.post(
            "/api/v1/ingestion/upload",
            files={"file": (filename or path.name, handle, "application/octet-stream")},
        )
