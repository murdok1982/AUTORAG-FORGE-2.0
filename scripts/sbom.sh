#!/usr/bin/env bash
# Genera un SBOM CycloneDX 1.5 local a partir de uv.lock y package-lock.json.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/env.sh"
OUTPUT="${1:-$ROOT/sbom.json}"
cd "$ROOT/backend"
uv run python -m app.security.sbom --root "$ROOT" --output "$OUTPUT"
echo "[sbom] no se envía ningún dato a la red"
