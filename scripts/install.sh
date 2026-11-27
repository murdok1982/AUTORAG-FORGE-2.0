#!/usr/bin/env bash
# Instalación nativa de AutoRAG-Forge 2.0. Sin Docker, sin privilegios.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
source "$ROOT/scripts/env.sh"

log() { printf '[install] %s\n' "$*"; }
fail() { printf '[install] ERROR: %s\n' "$*" >&2; exit 1; }

command -v uv >/dev/null 2>&1 || fail "uv no está instalado. Instálalo: curl -LsSf https://astral.sh/uv/install.sh | sh"

log "Creando directorios de almacenamiento (permisos 0700)"
mkdir -p storage/{library,assets,qdrant_db,backups,logs,tmp} inbox
chmod 700 storage storage/* inbox 2>/dev/null || true
touch inbox/.gitkeep storage/.gitkeep

if [[ ! -f .env ]]; then
  cp .env.example .env
  chmod 600 .env
  log ".env creado desde .env.example"
fi

log "Sincronizando entorno Python 3.12 con uv"
uv sync --project backend --frozen 2>/dev/null || uv sync --project backend

log "Verificando dependencias backend"
backend/.venv/bin/python - <<'PY'
import fastapi, fitz, ebooklib, docx, networkx, qdrant_client, PIL, numpy
print("deps-ok", fastapi.__version__, qdrant_client.__version__ if hasattr(qdrant_client, "__version__") else "qdrant")
PY

if ! command -v node >/dev/null 2>&1; then
  log "Node no encontrado: instalando LTS oficial en tools/node"
  mkdir -p tools
  VER="$("$ROOT/backend/.venv/bin/python" - <<'PY'
import json, urllib.request
data = json.load(urllib.request.urlopen("https://nodejs.org/dist/index.json", timeout=30))
lts = [r for r in data if r.get("lts")]
print(lts[0]["version"])
PY
)"
  ARCH="linux-x64"
  URL="https://nodejs.org/dist/${VER}/node-${VER}-${ARCH}.tar.xz"
  log "Descargando ${URL}"
  curl -fsSL "$URL" -o /tmp/autorag-node.tar.xz
  tar -xJf /tmp/autorag-node.tar.xz -C tools
  rm -f /tmp/autorag-node.tar.xz
  mv "tools/node-${VER}-${ARCH}" tools/node
  export PATH="$ROOT/tools/node/bin:$PATH"
fi
node -v
npm -v

log "Instalando frontend"
cd frontend
if [[ -f package-lock.json ]]; then npm ci; else npm install; fi
cd "$ROOT"

log "Verificación final"
backend/.venv/bin/python -c "import sys; print('python', sys.version.split()[0])"
node -v
log "Instalación completada. Siguiente paso: ./scripts/start.sh"
