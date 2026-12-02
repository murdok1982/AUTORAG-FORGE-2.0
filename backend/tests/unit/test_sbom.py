from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.security.sbom import build_sbom, generate, parse_npm_lock, parse_uv_lock


def test_parse_uv_lock(tmp_path: Path) -> None:
    lock = tmp_path / "uv.lock"
    lock.write_text(
        """
version = 1
[[package]]
name = "fastapi"
version = "0.115.0"

[[package]]
name = "httpx"
version = "0.27.2"
""",
        encoding="utf-8",
    )
    components = parse_uv_lock(lock)
    assert {item["name"] for item in components} == {"fastapi", "httpx"}
    assert components[0]["purl"].startswith("pkg:pypi/")


def test_parse_npm_lock_scoped_packages(tmp_path: Path) -> None:
    lock = tmp_path / "package-lock.json"
    lock.write_text(
        json.dumps(
            {
                "packages": {
                    "": {"version": "3.0.0"},
                    "node_modules/react": {"version": "18.3.1"},
                    "node_modules/@tanstack/react-query": {
                        "version": "5.59.0"
                    },
                }
            }
        ),
        encoding="utf-8",
    )
    components = parse_npm_lock(lock)
    assert {item["name"] for item in components} == {
        "react",
        "@tanstack/react-query",
    }
    scoped = next(item for item in components if item["name"].startswith("@"))
    assert scoped["purl"] == "pkg:npm/%40tanstack/react-query@5.59.0"


def test_build_sbom_deduplicates_and_sorts() -> None:
    sbom = build_sbom(
        [{"name": "a", "version": "1", "purl": "pkg:pypi/a@1"}],
        [
            {"name": "b", "version": "2", "purl": "pkg:npm/b@2"},
            {"name": "a", "version": "1", "purl": "pkg:pypi/a@1"},
        ],
    )
    assert sbom["bomFormat"] == "CycloneDX"
    assert sbom["specVersion"] == "1.5"
    assert [item["purl"] for item in sbom["components"]] == [
        "pkg:npm/b@2",
        "pkg:pypi/a@1",
    ]


def test_generate_with_missing_locks_returns_empty(tmp_path: Path) -> None:
    sbom = generate(tmp_path)
    assert sbom["components"] == []
    assert sbom["metadata"]["component"]["name"] == "autorag-forge"


def test_invalid_npm_lock_raises(tmp_path: Path) -> None:
    lock = tmp_path / "package-lock.json"
    lock.write_text(json.dumps({"lockfileVersion": 3}), encoding="utf-8")
    with pytest.raises(ValueError):
        parse_npm_lock(lock)


def test_invalid_uv_lock_raises(tmp_path: Path) -> None:
    lock = tmp_path / "uv.lock"
    lock.write_text("version = 1\npackage = 7\n", encoding="utf-8")
    with pytest.raises(ValueError):
        parse_uv_lock(lock)
