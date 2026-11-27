#!/usr/bin/env bash
# Backup consistente: usa la API si está activa; si no, el CLI offline.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/env.sh"
HOST="${AUTORAG_HOST:-127.0.0.1}"
PORT="${AUTORAG_PORT:-8000}"
TOKEN="${AUTORAG_API_TOKEN:-}"

if curl -sf "http://$HOST:$PORT/healthz" >/dev/null 2>&1; then
  echo "[backup] API activa: solicitando snapshot consistente"
  curl -sf -X POST "http://$HOST:$PORT/api/v1/maintenance/backup" \
    -H "Content-Type: application/json" \
    ${TOKEN:+-H "X-API-Token: $TOKEN"} \
    -d '{"verify": true}' | "$AUTORAG_VENV/bin/python" -m json.tool
else
  echo "[backup] API detenida: ejecutando backup offline"
  cd "$ROOT/backend"
  uv run python -m app.backup.cli create
fi
