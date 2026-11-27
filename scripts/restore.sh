#!/usr/bin/env bash
# Restauración en directorio aislado (nunca sobre la instalación activa).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/env.sh"
HOST="${AUTORAG_HOST:-127.0.0.1}"
PORT="${AUTORAG_PORT:-8000}"
TOKEN="${AUTORAG_API_TOKEN:-}"
BACKUP_ID="${1:-}"
TARGET="${2:-}"

if [[ -z "$BACKUP_ID" ]]; then
  echo "Uso: $0 <backup_id> [target_dir]" >&2
  echo "Backups disponibles:" >&2
  curl -sf "http://$HOST:$PORT/api/v1/maintenance/backups" ${TOKEN:+-H "X-API-Token: $TOKEN"} 2>/dev/null || true
  exit 2
fi

PAYLOAD="$("$AUTORAG_VENV/bin/python" - "$BACKUP_ID" "$TARGET" <<'PY'
import json, sys
print(json.dumps({"backup_id": sys.argv[1], "target_dir": sys.argv[2] or None}))
PY
)"

if curl -sf "http://$HOST:$PORT/healthz" >/dev/null 2>&1; then
  echo "[restore] API activa: restauración aislada vía API"
  curl -sf -X POST "http://$HOST:$PORT/api/v1/maintenance/restore" \
    -H "Content-Type: application/json" \
    ${TOKEN:+-H "X-API-Token: $TOKEN"} \
    -d "$PAYLOAD" | "$AUTORAG_VENV/bin/python" -m json.tool
else
  echo "[restore] API detenida: restauración offline"
  cd "$ROOT/backend"
  uv run python -m app.backup.cli restore "$BACKUP_ID" ${TARGET:+--target-dir "$TARGET"}
fi
