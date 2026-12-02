"""Generación de SBOM CycloneDX 1.5 a partir de los lockfiles locales.

No consulta la red ni envía datos: lee ``backend/uv.lock`` y
``frontend/package-lock.json`` y produce un inventario reproducible de
componentes con purl. El objetivo es trazabilidad de cadena de suministro, no
sustituir a un escáner de vulnerabilidades.
"""

from __future__ import annotations

import argparse
import json
import tomllib
from pathlib import Path
from typing import Any

SPEC_VERSION = "1.5"


def _component(name: str, version: str, ecosystem: str) -> dict[str, Any]:
    normalized = name.strip()
    if ecosystem == "npm" and normalized.startswith("@"):
        purl_name = normalized.replace("@", "%40", 1)
    else:
        purl_name = normalized.lower()
    return {
        "type": "library",
        "name": normalized,
        "version": version,
        "purl": f"pkg:{ecosystem}/{purl_name}@{version}",
    }


def parse_uv_lock(path: Path) -> list[dict[str, Any]]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    packages = data.get("package", [])
    if not isinstance(packages, list):
        raise ValueError("uv.lock inválido: falta la lista de paquetes")
    components: list[dict[str, Any]] = []
    for package in packages:
        if not isinstance(package, dict):
            continue
        name = str(package.get("name", "")).strip()
        version = str(package.get("version", "")).strip()
        if name and version:
            components.append(_component(name, version, "pypi"))
    return components


def parse_npm_lock(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    packages = data.get("packages")
    if not isinstance(packages, dict):
        raise ValueError("package-lock.json inválido: falta 'packages'")
    components: list[dict[str, Any]] = []
    for location, meta in packages.items():
        if not location or not isinstance(meta, dict):
            continue
        name = str(meta.get("name") or location.split("node_modules/")[-1]).strip()
        version = str(meta.get("version", "")).strip()
        if name and version:
            components.append(_component(name, version, "npm"))
    return components


def build_sbom(
    python_components: list[dict[str, Any]],
    node_components: list[dict[str, Any]],
    *,
    project_name: str = "autorag-forge",
    project_version: str = "3.0.0",
) -> dict[str, Any]:
    unique: dict[str, dict[str, Any]] = {}
    for component in [*python_components, *node_components]:
        unique[component["purl"]] = component
    return {
        "bomFormat": "CycloneDX",
        "specVersion": SPEC_VERSION,
        "version": 1,
        "metadata": {
            "component": {
                "type": "application",
                "name": project_name,
                "version": project_version,
            },
            "tools": [{"name": "autorag-forge-sbom", "version": project_version}],
        },
        "components": sorted(unique.values(), key=lambda item: item["purl"]),
    }


def generate(
    root: Path,
    *,
    uv_lock: Path | None = None,
    npm_lock: Path | None = None,
) -> dict[str, Any]:
    uv_path = uv_lock or root / "backend" / "uv.lock"
    npm_path = npm_lock or root / "frontend" / "package-lock.json"
    return build_sbom(
        parse_uv_lock(uv_path) if uv_path.exists() else [],
        parse_npm_lock(npm_path) if npm_path.exists() else [],
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Genera SBOM CycloneDX 1.5")
    parser.add_argument("--root", default=".")
    parser.add_argument("--output", default="sbom.json")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    sbom = generate(root)
    Path(args.output).write_text(
        json.dumps(sbom, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"SBOM escrito en {args.output} ({len(sbom['components'])} componentes)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
