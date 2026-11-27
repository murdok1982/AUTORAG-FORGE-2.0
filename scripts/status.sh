#!/usr/bin/env bash
# Estado del servicio y salud de motores.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/env.sh"
STORAGE="${AUTORAG_STORAGE_DIR:-$ROOT/storage}"
PID_FILE="$STORAGE/autorag.pid"
HOST="${AUTORAG_HOST:-127.0.0.1}"
PORT="${AUTORAG_PORT:-8000}"

if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "Proceso: activo (PID $(cat "$PID_FILE"))"
else
  echo "Proceso: detenido"
fi

if curl -sf "http://$HOST:$PORT/api/v1/system/health" -o /tmp/autorag-health.json 2>/dev/null; then
  "$AUTORAG_VENV/bin/python" - <<'PY'
import json
from pathlib import Path
data = json.loads(Path("/tmp/autorag-health.json").read_text())
print(f"API: {data['status']} | uptime {data['uptime_s']}s | v{data['version']}")
for name, engine in data["engines"].items():
    print(f"  {name:10s} {engine.get('status')}")
print(f"Embeddings: {data['embeddings']['version']} ({data['embeddings']['backend']})")
print(f"Documentos: {data['counts'].get('documents')} | chunks: {data['counts'].get('chunks')}")
PY
else
  echo "API: no responde en http://$HOST:$PORT"
  exit 1
fi
