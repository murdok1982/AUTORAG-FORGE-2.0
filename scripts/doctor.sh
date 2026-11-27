#!/usr/bin/env bash
# Diagnóstico del sistema. Salida legible o JSON (--json).
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/env.sh"
JSON_MODE=0
[[ "${1:-}" == "--json" ]] && JSON_MODE=1
HOST="${AUTORAG_HOST:-127.0.0.1}"
PORT="${AUTORAG_PORT:-8000}"

DATA="$("$AUTORAG_VENV/bin/python" - <<'PY'
import importlib.util, json, os, shutil, socket, sqlite3, subprocess
from pathlib import Path

root = Path(os.environ["AUTORAG_ROOT"])
HOST = os.environ.get("AUTORAG_HOST", "127.0.0.1")
PORT = os.environ.get("AUTORAG_PORT", "8000")
storage = Path(os.environ.get("AUTORAG_STORAGE_DIR", root / "storage"))
checks = []

def add(name, ok, detail, level="core"):
    checks.append({"name": name, "ok": bool(ok), "detail": detail, "level": level})

venv_python = Path(os.environ["AUTORAG_VENV"]) / "bin" / "python"
add("entorno_python", venv_python.exists() and venv_python.is_file(), str(venv_python))
node = shutil.which("node")
add("node", bool(node), node or "no instalado (solo necesario para frontend)", "warning")
add("disco", shutil.disk_usage(storage if storage.exists() else root).free > 2 * 1024**3,
    f"{shutil.disk_usage(storage if storage.exists() else root).free / 1024**3:.1f} GiB libres")

db_path = storage / "app.db"
if db_path.exists():
    try:
        with sqlite3.connect(str(db_path)) as conn:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
            docs = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        add("sqlite", integrity == "ok", f"integrity={integrity}, documents={docs}")
    except Exception as exc:
        add("sqlite", False, f"{type(exc).__name__}: {exc}")
else:
    add("sqlite", True, "base de datos aún no creada (se creará al arrancar)")

add("qdrant_dir", (storage / "qdrant_db").exists(), str(storage / "qdrant_db"), "warning")
add("ocr", importlib.util.find_spec("rapidocr_onnxruntime") is not None,
    "rapidocr_onnxruntime", "warning")
add("parser_sandbox", importlib.util.find_spec("resource") is not None,
    "subprocess + setrlimit disponibles", "core")
tmp = storage / "tmp"
add("storage_tmp", tmp.exists() and os.access(tmp, os.W_OK), str(tmp), "warning")
loopback_bind = HOST in {"127.0.0.1", "::1", "localhost"}
public_ack = os.environ.get("AUTORAG_ALLOW_PUBLIC_BIND", "false").lower() == "true"
add("bind", loopback_bind or public_ack,
    HOST + (" (loopback)" if loopback_bind else " (público con ACK explícito)"),
    "core")
add("admin_session", True,
    "cookie HttpOnly + CSRF" if os.environ.get("AUTORAG_API_TOKEN") else "modo local sin token",
    "info")

def http_ok(url):
    try:
        import urllib.request
        with urllib.request.urlopen(url, timeout=1.5) as response:
            return response.status < 500
    except Exception:
        return False

add("ollama", http_ok("http://127.0.0.1:11434/api/tags"),
    "Ollama local (degradación si no está disponible)", "warning")
add("api", http_ok(f"http://{HOST}:{PORT}/healthz"),
    f"http://{HOST}:{PORT}/healthz", "warning")

optimizer = root / "frontend" / "dist" / "index.html"
add("frontend_build", optimizer.exists(), str(optimizer), "warning")

print(json.dumps({"checks": checks,
                  "ok": all(c["ok"] for c in checks if c["level"] == "core")}))
PY
)"

if [[ "$JSON_MODE" -eq 1 ]]; then
  printf '%s\n' "$DATA"
else
  printf '%s' "$DATA" | "$AUTORAG_VENV/bin/python" -c '
import json, sys
data = json.load(sys.stdin)
for check in data["checks"]:
    mark = "OK  " if check["ok"] else ("WARN" if check["level"] in {"warning", "info"} else "FAIL")
    print("[{}] {:16s} {}".format(mark, check["name"], check["detail"]))
print()
print("Resultado:", "sistema operativo" if data["ok"] else "revisar fallos críticos")
'
fi

printf '%s' "$DATA" | "$AUTORAG_VENV/bin/python" -c 'import json,sys; sys.exit(0 if json.load(sys.stdin)["ok"] else 1)'
