#!/usr/bin/env bash
# Detiene la API de forma limpia.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/env.sh"
STORAGE="${AUTORAG_STORAGE_DIR:-$ROOT/storage}"
PID_FILE="$STORAGE/autorag.pid"

if [[ ! -f "$PID_FILE" ]]; then
  echo "AutoRAG-Forge no está en ejecución (sin PID file)"
  exit 0
fi

PID="$(cat "$PID_FILE")"
if ! kill -0 "$PID" 2>/dev/null; then
  echo "Proceso $PID no existe; limpiando PID file"
  rm -f "$PID_FILE"
  exit 0
fi

kill -TERM "$PID" 2>/dev/null || true
for _ in $(seq 1 40); do
  if ! kill -0 "$PID" 2>/dev/null; then
    rm -f "$PID_FILE"
    echo "AutoRAG-Forge detenido"
    exit 0
  fi
  sleep 0.25
done
kill -KILL "$PID" 2>/dev/null || true
rm -f "$PID_FILE"
echo "AutoRAG-Forge detenido forzosamente"
