from __future__ import annotations

import time
from pathlib import Path

import pytest

from app.ingestion.sandbox import parse_in_sandbox
from tests.conftest import make_settings


def test_sandbox_parses_text_in_isolated_process(tmp_path: Path, fixtures: dict[str, Path]) -> None:
    settings = make_settings(
        tmp_path,
        parser_sandbox_enabled=True,
        parser_memory_limit_mb=1024,
        parser_timeout_seconds=60,
    )
    parsed = parse_in_sandbox(
        "txt", fixtures["txt"], original_name="sample.txt", settings=settings
    )
    assert parsed.blocks
    assert parsed.parser_version
    # Los directorios temporales del sandbox se eliminan siempre.
    assert list((settings.tmp_path).glob("autorag-parse-*")) == []


def test_sandbox_enforces_timeout(tmp_path: Path, fixtures: dict[str, Path]) -> None:
    settings = make_settings(
        tmp_path,
        parser_sandbox_enabled=True,
        parser_timeout_seconds=0.1,
    )
    started = time.monotonic()
    with pytest.raises(Exception, match="timeout"):
        parse_in_sandbox(
            "pdf", fixtures["scanned"], original_name="scanned.pdf", settings=settings
        )
    assert time.monotonic() - started < 30
    assert list((settings.tmp_path).glob("autorag-parse-*")) == []


def test_sandbox_reports_worker_failure(tmp_path: Path, fixtures: dict[str, Path]) -> None:
    settings = make_settings(tmp_path, parser_sandbox_enabled=True)
    with pytest.raises(Exception, match=r"formato|Formato|inválido"):
        parse_in_sandbox(
            "formato-inexistente",
            fixtures["txt"],
            original_name="x.txt",
            settings=settings,
        )
