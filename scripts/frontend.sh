#!/usr/bin/env bash
# Frontend sobre volumen exFAT: node_modules se instala en ext4 ($AUTORAG_DATA_HOME/frontend)
# y el código se sincroniza desde el repositorio. El build se copia de vuelta a frontend/dist.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/env.sh"
export PATH="$AUTORAG_NODE_HOME/bin:$PATH"
SRC="$ROOT/frontend"
BUILD_DIR="${AUTORAG_FRONTEND_BUILD:-$AUTORAG_DATA_HOME/frontend}"
COMMAND="${1:-install}"

command -v rsync >/dev/null 2>&1 || { echo "[frontend] rsync es necesario" >&2; exit 1; }
mkdir -p "$BUILD_DIR"
rsync -a --delete \
  --exclude node_modules --exclude dist --exclude test-results --exclude playwright-report \
  "$SRC/" "$BUILD_DIR/"
cd "$BUILD_DIR"

sync_lock() {
  if [[ -f package-lock.json ]]; then cp package-lock.json "$SRC/package-lock.json"; fi
}

ensure_deps() {
  local hash marker
  hash="$(sha256sum package.json | awk '{print $1}')"
  marker="node_modules/.autorag-install-hash"
  if [[ ! -d node_modules ]] || [[ ! -f "$marker" ]] || [[ "$(cat "$marker")" != "$hash" ]]; then
    echo "[frontend] instalando dependencias en $BUILD_DIR"
    npm install --no-audit --no-fund
    echo "$hash" > "$marker"
    sync_lock
  fi
}

case "$COMMAND" in
  install)
    ensure_deps
    sync_lock
    ;;
  dev)
    ensure_deps
    echo "[frontend] Vite en http://127.0.0.1:5173 (sincronizando cambios desde el repositorio)"
    ( while true; do
        rsync -a --delete --exclude node_modules --exclude dist "$SRC/" "$BUILD_DIR/" >/dev/null 2>&1 || true
        sleep 1
      done ) &
    SYNC_PID=$!
    trap 'kill $SYNC_PID 2>/dev/null || true' EXIT
    npm run dev
    ;;
  build)
    ensure_deps
    npm run build
    rm -rf "$SRC/dist"
    cp -a dist "$SRC/dist"
    echo "[frontend] build copiado a $SRC/dist"
    ;;
  typecheck|test|lint)
    ensure_deps
    npm run "$COMMAND"
    sync_lock
    ;;
  e2e)
    ensure_deps
    npm run build
    rm -rf "$SRC/dist"
    cp -a dist "$SRC/dist"
    npx playwright test
    ;;
  preview)
    ensure_deps
    npm run preview
    ;;
  *)
    echo "Uso: $0 {install|dev|build|typecheck|lint|test|e2e|preview}" >&2
    exit 2
    ;;
esac
