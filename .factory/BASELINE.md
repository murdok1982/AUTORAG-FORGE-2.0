# BASELINE — AUTORAG-FORGE 3.0

- **Fecha de medición:** 2026-12-02
- **Commit de partida:** `729f4e3` (docs: corrige rango de cobertura de modulos criticos)
- **Entorno:** Linux nativo, Python 3.12 (uv venv en `~/.local/share/autorag-forge/venv`),
  Node LTS local en `~/.local/share/autorag-forge/node`, sin Ollama accesible
  (`http://127.0.0.1:9` en tests), sin Docker.

## 1. Baseline medido antes de cambios

| Prueba | Comando | Resultado |
|---|---|---|
| Backend | `cd backend && uv run pytest -q` | **269 passed**, 1 warning (deprecación TestClient) |
| Lint | `uv run ruff check .` | All checks passed |
| Tipos | `uv run mypy app` | Success: 90 source files |
| Cobertura | `uv run pytest --cov=app` | **83 %** (6795 stmts, 1156 miss) |
| Frontend typecheck | `bash scripts/frontend.sh typecheck` | PASS (tsc --noEmit) |
| Frontend lint | `bash scripts/frontend.sh lint` | PASS (`eslint --max-warnings=0`) |
| Frontend unit | `bash scripts/frontend.sh test` | **16 passed / 5 files** |
| Frontend build | `bash scripts/frontend.sh build` | PASS (Vite, 6.23 s) |

## 2. Estado tras las correcciones V3 (commit `f7aa5bb`)

| Prueba | Resultado |
|---|---|
| Backend | **407 passed** (cierre V3) |
| Lint | All checks passed |
| Tipos | Success: 91 source files |
| Cobertura total | **84 %** en `f7aa5bb`; **85 %** al cierre de V3 (7726 stmts, 1168 miss) |
| `app/rag/claims.py` | **99 %** (nuevo) |
| `app/rag/citations.py` | **83 %** (antes 58 %) |
| `app/rag/service.py` | **82 %** (antes 76 %) |

### Módulos con cobertura crítica insuficiente (sin cambios)

| Módulo | Cobertura | Riesgo |
|---|---|---|
| `app/ingestion/parser_worker.py` | 0 % | Se ejerce vía subproceso real en `test_parser_sandbox` |
| `app/backup/cli.py` | 0 % | CLI sin tests |
| `app/pipeline/watcher.py` | 26 % | Watcher poco probado |
| `app/api/ws.py` | 28 % | WebSocket opcional |
| `app/llm/rerank.py` | 58 % | Ruta LLM no cubierta |
| `app/llm/ollama.py` | 63 % | Ramas de error/visión no cubiertas |

## 3. Reproducibilidad

```bash
# Backend
export PATH="$HOME/.local/share/autorag-forge/venv/bin:$PATH"
export UV_PROJECT_ENVIRONMENT="$HOME/.local/share/autorag-forge/venv"
cd backend && uv run pytest -q
uv run pytest -q --cov=app --cov-report=term-missing
uv run ruff check . && uv run mypy app

# Frontend (instala Node local si falta)
bash scripts/frontend.sh typecheck
bash scripts/frontend.sh lint
bash scripts/frontend.sh test
bash scripts/frontend.sh build
```

## 4. Limitaciones del entorno (declaradas, no simuladas)

1. **Ollama no disponible:** la suite usa un endpoint cerrado; se prueba la
   degradación, no inferencia real. La respuesta extractiva se etiqueta.
2. **VLM no verificable:** no hay modelo de visión instalado; la ruta VLM es
   opcional y su ausencia no bloquea la ingesta.
3. **exFAT:** el repositorio vive en un volumen exFAT; `node_modules` y `venv`
   residen en ext4. `frontend/dist` se copia de vuelta.
4. **Un solo worker:** no se mide concurrencia multi-worker ni 1M chunks.
5. **Sin GPU:** perfiles CPU; VRAM no detectable.

## 5. Artefactos de evidencia

- `.factory/AUDIT_V3.md` — hallazgos A-01…A-07.
- `.factory/TASKS.md` §PHASE V3 — backlog y evidencia ejecutada.
- `.factory/TEST_STRATEGY.md` — estrategia vigente.
- Commits: `ce9c544` (citas/SSE), `f7aa5bb` (claims).

## 6. Criterio de aceptación del baseline

El baseline se considera **válido** porque:

- [x] La suite se ejecutó y pasó (no se asume por README).
- [x] Lint y tipos se ejecutaron sin errores.
- [x] La cobertura se midió con `--cov` y se registran sus brechas.
- [x] El frontend se verificó con typecheck, lint, unit y build.
- [x] Las limitaciones del entorno están explícitas.
- [ ] Cobertura global 90 % (objetivo, no alcanzado: 85 % tras V3).
- [ ] Referencias SDD 100 % resolubles (en curso: V3-004).
