#!/usr/bin/env bash
# Instalación nativa de AutoRAG-Forge 2.0. Sin Docker, sin privilegios.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
source "$ROOT/scripts/env.sh"

log() { printf '[install] %s\n' "$*"; }
fail() { printf '[install] ERROR: %s\n' "$*" >&2; exit 1; }

command -v uv >/dev/null 2>&1 || fail "uv no está instalado. Instálalo: curl -LsSf https://astral.sh/uv/install.sh | sh"

STORAGE="${AUTORAG_STORAGE_DIR:-$ROOT/storage}"
INBOX="${AUTORAG_INBOX_DIR:-$ROOT/inbox}"
log "Creando directorios de almacenamiento en $STORAGE"
mkdir -p "$STORAGE"/{library,assets,qdrant_db,backups,logs,tmp} "$INBOX"
chmod 700 "$STORAGE" "$STORAGE"/* "$INBOX" 2>/dev/null || true
touch "$INBOX/.gitkeep" "$STORAGE/.gitkeep"

if [[ ! -f .env ]]; then
  cp .env.example .env
  chmod 600 .env 2>/dev/null || true
  log ".env creado desde .env.example"
fi

log "Sincronizando entorno Python 3.12 con uv"
uv sync --project backend --frozen 2>/dev/null || uv sync --project backend

log "Verificando dependencias backend"
"$AUTORAG_VENV/bin/python" - <<'PY'
import docx, ebooklib, fastapi, networkx, numpy, pymupdf, qdrant_client
from PIL import Image
print("deps-ok", fastapi.__version__, qdrant_client.__version__)
PY

if ! command -v node >/dev/null 2>&1; then
  log "Node no encontrado: instalando LTS oficial en $AUTORAG_NODE_HOME"
  VER="$("$AUTORAG_VENV/bin/python" - <<'PY'
import json, urllib.request
data = json.load(urllib.request.urlopen("https://nodejs.org/dist/index.json", timeout=30))
lts = [row for row in data if row.get("lts")]
print(lts[0]["version"])
PY
)"
  ARCH="linux-x64"
  TMP_TAR="/tmp/autorag-node-${VER}.tar.xz"
  log "Descargando Node ${VER}"
  curl -fsSL "https://nodejs.org/dist/${VER}/node-${VER}-${ARCH}.tar.xz" -o "$TMP_TAR"
  mkdir -p "$AUTORAG_DATA_HOME"
  tar -xJf "$TMP_TAR" -C "$AUTORAG_DATA_HOME"
  rm -f "$TMP_TAR"
  rm -rf "$AUTORAG_NODE_HOME"
  mv "$AUTORAG_DATA_HOME/node-${VER}-${ARCH}" "$AUTORAG_NODE_HOME"
  export PATH="$AUTORAG_NODE_HOME/bin:$PATH"
fi
node -v
npm -v

log "Instalando y compilando frontend (node_modules en ext4 por exFAT)"
bash "$ROOT/scripts/frontend.sh" build

log "Verificación final"
"$AUTORAG_VENV/bin/python" -c "import sys; print('python', sys.version.split()[0])"
node -v
bash "$ROOT/scripts/doctor.sh" || true
log "Instalación completada. Siguiente paso: ./scripts/start.sh"
