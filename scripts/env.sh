#!/usr/bin/env bash
# Entorno común para AutoRAG-Forge 2.0.
# El repositorio puede vivir en un volumen exFAT (sin symlinks/permisos POSIX):
# el venv y Node se alojan en $HOME/.local/share/autorag-forge.
set -euo pipefail
SCRIPT_PATH="${BASH_SOURCE[0]:-$0}"
AUTORAG_ROOT="$(cd "$(dirname "$SCRIPT_PATH")/.." && pwd)"
export AUTORAG_ROOT
export AUTORAG_DATA_HOME="${AUTORAG_DATA_HOME:-$HOME/.local/share/autorag-forge}"
export AUTORAG_VENV="${AUTORAG_VENV:-$AUTORAG_DATA_HOME/venv}"
export AUTORAG_NODE_HOME="${AUTORAG_NODE_HOME:-$AUTORAG_DATA_HOME/node}"
export UV_PROJECT_ENVIRONMENT="$AUTORAG_VENV"
export UV_CACHE_DIR="${UV_CACHE_DIR:-$HOME/.cache/uv}"
export PATH="$AUTORAG_NODE_HOME/bin:$AUTORAG_VENV/bin:$PATH"
export AUTORAG_STORAGE_DIR="${AUTORAG_STORAGE_DIR:-$AUTORAG_ROOT/storage}"
export AUTORAG_INBOX_DIR="${AUTORAG_INBOX_DIR:-$AUTORAG_ROOT/inbox}"
mkdir -p "$AUTORAG_DATA_HOME"
