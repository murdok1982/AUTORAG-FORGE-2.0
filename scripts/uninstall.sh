#!/usr/bin/env bash
# Desinstalación. Por defecto conserva los datos del usuario.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
source "$ROOT/scripts/env.sh"

PURGE=0
CONFIRM=0
for arg in "$@"; do
  case "$arg" in
    --purge-data) PURGE=1 ;;
    --yes) CONFIRM=1 ;;
    *) echo "Opción desconocida: $arg" >&2; exit 2 ;;
  esac
done

echo "[uninstall] deteniendo servicio"
bash scripts/stop.sh || true

if [[ "$PURGE" -eq 1 ]]; then
  if [[ "$CONFIRM" -ne 1 ]]; then
    echo "Para borrar storage/ e inbox/ añade --yes. Abortado sin cambios." >&2
    exit 2
  fi
  echo "[uninstall] eliminando datos de usuario (storage/ e inbox/)"
  rm -rf storage inbox
fi

echo "[uninstall] eliminando artefactos de build"
rm -rf frontend/dist frontend/node_modules backend/.pytest_cache
echo "[uninstall] entorno Python en $AUTORAG_VENV (elimínalo manualmente si lo deseas)"
echo "[uninstall] completado. Los datos se conservan salvo --purge-data --yes."
