# Instalación — AutoRAG-Forge 2.0

Guía reproducible para Linux nativo. **No se usa Docker, Kubernetes ni servicios cloud.**

## 1. Requisitos

| Componente | Mínimo | Notas |
| --- | --- | --- |
| Linux x86_64 | glibc moderno | Desarrollo y ejecución nativa |
| `uv` | ≥ 0.5 | Gestiona Python 3.12 y dependencias |
| Python | 3.12 | `uv` lo descarga automáticamente |
| Node.js | ≥ 20.19 / 22.12 | Solo para compilar/desarrollar el frontend |
| RAM | 8 GB | 15 GB recomendado para Ollama 14B |
| Disco | 10 GB libres | Modelos y biblioteca aparte |
| Ollama | opcional | `http://127.0.0.1:11434` |

El backend fija `requires-python = ">=3.12,<3.13"` por compatibilidad de ruedas nativas (onnxruntime, Pillow, Qdrant). El launcher usa `uv`, no el Python del sistema.

## 2. Instalación rápida

```bash
git clone https://github.com/murdok1982/AUTORAG-FORGE-2.0.git
cd AUTORAG-FORGE-2.0
make install
./scripts/start.sh
```

Abrir `http://127.0.0.1:8000`.

`make install` ejecuta:

1. Creación de `storage/` e `inbox/` (0700 cuando el FS lo permite).
2. Copia de `.env.example` → `.env` si no existe.
3. `uv sync` con Python 3.12 en `$AUTORAG_VENV`.
4. Instalación local de Node LTS en `$AUTORAG_NODE_HOME` si no hay `node`.
5. `npm install` del frontend en un directorio ext4 y compilación de dependencias.
6. Verificación de imports y `doctor.sh`.

## 3. Instalar `uv`

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
# reinicia la shell o:
export PATH="$HOME/.local/bin:$PATH"
uv --version
```

## 4. Node local (sin sudo)

Si no hay Node en el sistema, `scripts/install.sh` descarga el LTS oficial y lo extrae en:

```text
$HOME/.local/share/autorag-forge/node
```

`scripts/env.sh` añade ese `bin` al `PATH`. Funciona sin permisos de administrador.

## 5. Volumen exFAT / NTFS

El repositorio puede estar en exFAT, pero ese sistema de archivos **no soporta symlinks ni permisos POSIX**. Por eso:

- El venv vive en `$HOME/.local/share/autorag-forge/venv` (`UV_PROJECT_ENVIRONMENT`).
- Node vive en `$HOME/.local/share/autorag-forge/node`.
- `node_modules` se instala en `$HOME/.local/share/autorag-forge/frontend` y `scripts/frontend.sh` sincroniza el código y devuelve `frontend/dist`.
- `chmod 0700` puede no aplicarse; `doctor.sh` y la documentación lo advierten.

Variables para personalizar:

```bash
export AUTORAG_DATA_HOME="$HOME/.local/share/autorag-forge"
export AUTORAG_VENV="$AUTORAG_DATA_HOME/venv"
export AUTORAG_NODE_HOME="$AUTORAG_DATA_HOME/node"
export AUTORAG_FRONTEND_BUILD="$AUTORAG_DATA_HOME/frontend"
```

En ext4 todo funciona igual, pero puedes mantener los valores por defecto sin problema.

## 6. Ollama (IA local, opcional pero recomendado)

```bash
# Instalación oficial (elige el método de tu distribución)
curl -fsSL https://ollama.com/install.sh | sh   # revisa el script antes de ejecutarlo

ollama serve &                                  # 127.0.0.1:11434
ollama pull bge-m3                              # embeddings
ollama pull qwen2.5:14b                         # chat/razonamiento
ollama pull qwen2.5vl:7b                        # VLM opcional
```

En **Control → Modelos → Descubrir**, selecciona los modelos y guarda. Si cambias el modelo de embeddings, pulsa **Reindexar corpus** (la UI lo indica). El sistema nunca cambia de modelo en silencio.

**Sin Ollama** el sistema sigue operativo:

- Embeddings `hash-512-v1` (deterministas, sin semántica de modelo).
- Respuestas `extractive_fallback` con fragmentos literales citados.
- Health muestra `ollama: unavailable` y la UI lo declara.

## 7. Configuración

Copia `.env.example` a `.env` y ajusta. Variables relevantes:

| Variable | Default | Descripción |
| --- | --- | --- |
| `AUTORAG_HOST` | `127.0.0.1` | Bind local. No exponer sin proxy autenticado |
| `AUTORAG_PORT` | `8000` | Puerto de la API y del frontend compilado |
| `AUTORAG_STORAGE_DIR` | `storage` | Datos, DB, Qdrant, assets, backups |
| `AUTORAG_INBOX_DIR` | `inbox` | Watcher de importación |
| `AUTORAG_API_TOKEN` | vacío | Token admin opcional (`X-API-Token`); la UI lo canjea por cookie HttpOnly |
| `AUTORAG_SESSION_TTL_MINUTES` | 480 | Duración de la sesión administrativa |
| `AUTORAG_RATE_LIMIT_MAX_KEYS` | 10000 | Cota de memoria del rate limiter |
| `AUTORAG_ALLOW_PUBLIC_BIND` | false | Exponer fuera de loopback (explícito, no recomendado) |
| `PARSER_SANDBOX_ENABLED` | true | Parsers en subproceso aislado |
| `PARSER_MEMORY_LIMIT_MB` | 3072 | Límite de memoria del parser (OCR requiere ≥3072 medido) |
| `PARSER_TIMEOUT_SECONDS` | 300 | Timeout de parsing |
| `MAX_PDF_PAGES` | 5000 | Límite de páginas por PDF |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Solo loopback permitido |
| `MAX_CONCURRENT_JOBS` | `1` | Jobs simultáneos |
| `MAX_EMBEDDING_BATCH_SIZE` | `8` | Lote de embeddings |
| `JOB_LEASE_SECONDS` | `120` | Lease de worker |
| `JOB_RETRY_LIMIT` | `5` | Reintentos antes de DLQ |
| `OCR_ENABLED` | `true` | OCR selectivo RapidOCR |
| `RESOURCE_PROFILE` | `BALANCED` | ECO / BALANCED / PERFORMANCE / MANUAL |

`.env` está en `.gitignore` y se crea con permisos restringidos cuando el FS lo permite.

## 8. Verificación de la instalación

```bash
./scripts/doctor.sh            # legible
./scripts/doctor.sh --json     # automatizable (exit 0 si el núcleo está OK)
./scripts/start.sh
./scripts/status.sh
curl -s http://127.0.0.1:8000/api/v1/system/health | jq
```

Debe observarse:

- `database: ok`, `fts: ok`, `qdrant: ok`.
- `ocr: ok` si RapidOCR está disponible.
- `ollama: ok` solo si el servicio responde.
- `worker: running` si `WORKER_ENABLED=true`.

## 9. Reinstalación limpia

```bash
./scripts/stop.sh
# conserva datos
rm -rf "$HOME/.local/share/autorag-forge/venv" \
       "$HOME/.local/share/autorag-forge/frontend" \
       "$HOME/.local/share/autorag-forge/node"
make install

# borrado total de datos (irreversible)
./scripts/uninstall.sh --purge-data --yes
```

## 10. Desinstalación

```bash
./scripts/uninstall.sh                 # detiene y limpia build; conserva storage/
./scripts/uninstall.sh --purge-data --yes  # borra storage/ e inbox/
```

## 11. Problemas frecuentes de instalación

| Síntoma | Causa | Solución |
| --- | --- | --- |
| `failed to symlink ... Operation not permitted` | venv en exFAT | Usa `scripts/env.sh` / `UV_PROJECT_ENVIRONMENT` en ext4 |
| `npm ERR! EPERM symlink` | `node_modules` en exFAT | Usa `scripts/frontend.sh` (build en ext4) |
| `uv: command not found` | PATH | Añade `~/.local/bin` al PATH |
| `ruff/mypy no instalados` | sync incompleto | `cd backend && uv sync` |
| OCR no disponible | RapidOCR/onnxruntime | `cd backend && uv sync`; revisa `doctor.sh` |
| Ollama no detectado | servicio parado o puerto distinto | `ollama serve`; `OLLAMA_BASE_URL` loopback |
| Qdrant bloqueado | dos procesos intentando escribir | Usa un solo `start.sh`; nunca dos uvicorn sobre el mismo `storage/qdrant_db` |

Más casos en [TROUBLESHOOTING.md](TROUBLESHOOTING.md).
