#!/usr/bin/env bash
# Arranca la API en 127.0.0.1 (un único proceso propietario de Qdrant).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/env.sh"
cd "$ROOT"
STORAGE="${AUTORAG_STORAGE_DIR:-$ROOT/storage}"
mkdir -p "$STORAGE/logs" "$STORAGE/tmp"

PID_FILE="$STORAGE/autorag.pid"
LOG_FILE="$STORAGE/logs/server.log"

if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "AutoRAG-Forge ya está en ejecución (PID $(cat "$PID_FILE"))"
  exit 0
fi

HOST="${AUTORAG_HOST:-127.0.0.1}"
PORT="${AUTORAG_PORT:-8000}"

cd "$ROOT/backend"
nohup uv run uvicorn app.main:app --host "$HOST" --port "$PORT" --workers 1 \
  >>"$LOG_FILE" 2>&1 &
echo $! >"$PID_FILE"
echo "Iniciando AutoRAG-Forge en http://$HOST:$PORT (PID $(cat "$PID_FILE"))"

for _ in $(seq 1 60); do
  if curl -sf "http://$HOST:$PORT/api/v1/system/health" >/dev/null 2>&1; then
    echo "API lista: http://$HOST:$PORT"
    exit 0
  fi
  if ! kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "El proceso terminó durante el arranque. Últimas líneas:" >&2
    tail -n 30 "$LOG_FILE" >&2
    rm -f "$PID_FILE"
    exit 1
  fi
  sleep 0.5
done
echo "Timeout esperando la API. Revisa $LOG_FILE" >&2
exit 1
