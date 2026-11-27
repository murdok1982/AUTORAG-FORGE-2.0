#!/usr/bin/env bash
# Actualización segura: código, dependencias y build. Nunca toca storage/.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
source "$ROOT/scripts/env.sh"

if [[ -d .git ]] && git remote get-url origin >/dev/null 2>&1; then
  echo "[update] git pull --ff-only"
  git pull --ff-only
fi
echo "[update] dependencias Python"
cd backend && uv sync && cd "$ROOT"
echo "[update] dependencias frontend"
cd frontend
if [[ -f package-lock.json ]]; then npm ci; else npm install; fi
npm run build
cd "$ROOT"
echo "[update] verificación"
(cd backend && uv run python -c "import app.main; print('backend import OK')")
bash scripts/doctor.sh || true
echo "[update] completado. Reinicia con ./scripts/stop.sh && ./scripts/start.sh"
