from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.config import Settings
from tests.conftest import make_settings


def test_defaults_and_paths(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    assert settings.host == "127.0.0.1"
    assert settings.is_loopback
    assert settings.storage_path == (tmp_path / "storage").resolve()
    assert settings.db_path.name == "app.db"
    assert settings.inbox_path == (tmp_path / "inbox").resolve()
    assert settings.max_file_size_bytes == settings.max_file_size_mb * 1024 * 1024
    settings.ensure_directories()
    for directory in (
        settings.library_path,
        settings.assets_path,
        settings.qdrant_path,
        settings.backups_path,
        settings.logs_path,
    ):
        assert directory.is_dir()


def test_relative_paths_resolve_inside_repo() -> None:
    settings = Settings(_env_file=None, AUTORAG_STORAGE_DIR="storage_test_x")
    assert settings.storage_path.is_absolute()
    assert "storage_test_x" in str(settings.storage_path)


def test_invalid_port_rejected() -> None:
    with pytest.raises(PydanticValidationError):
        Settings(_env_file=None, AUTORAG_PORT=70000)


def test_non_loopback_ollama_rejected() -> None:
    with pytest.raises(PydanticValidationError):
        Settings(_env_file=None, OLLAMA_BASE_URL="http://example.com:11434")


def test_cors_parsing(tmp_path: Path) -> None:
    settings = make_settings(
        tmp_path, AUTORAG_CORS_ORIGINS="http://127.0.0.1:5173, http://localhost:5173"
    )
    assert settings.cors_origins == ["http://127.0.0.1:5173", "http://localhost:5173"]


def test_disabling_parser_sandbox_requires_explicit_ack(tmp_path: Path) -> None:
    with pytest.raises(PydanticValidationError, match="UNSAFE_PARSER"):
        Settings(
            _env_file=None,
            AUTORAG_STORAGE_DIR=str(tmp_path / "storage"),
            parser_sandbox_enabled=False,
        )
    allowed = Settings(
        _env_file=None,
        AUTORAG_STORAGE_DIR=str(tmp_path / "storage"),
        parser_sandbox_enabled=False,
        AUTORAG_ALLOW_UNSAFE_PARSER=True,
    )
    assert allowed.parser_sandbox_enabled is False
    assert allowed.allow_unsafe_parser is True


def test_negative_limits_rejected() -> None:
    with pytest.raises(PydanticValidationError):
        Settings(_env_file=None, MAX_FILE_SIZE_MB=0)
    with pytest.raises(PydanticValidationError):
        Settings(_env_file=None, MAX_DECOMPRESSION_RATIO=3)
