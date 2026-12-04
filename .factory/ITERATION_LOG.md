# ITERATION LOG — AUTORAG-FORGE 2.0

Registro cronológico append-only. Formato: fecha · tarea · agente · archivos · cambios · pruebas · salida real · errores · resultado.

---

## 2026-11-27 · FASE 0 · @architect
- **Tareas:** T-001, T-002 (planificación)
- **Inspección del entorno:**
  - `python3 --version` → `Python 3.14.10`; `uv 0.13.9`; Python 3.12.16 disponible vía uv.
  - `node`/`npm` ausentes; `ollama` ausente; `nvidia-smi` ausente; `tesseract` ausente.
  - RAM 15 GiB, 8 CPUs, disco 418 GB libres; red disponible (pypi/npm 200 OK).
  - Repositorio inicial: solo `PROMPT_MAESTRO_AUTORAG_FORGE_2.0.md`; `git init` realizado.
- **Decisiones:** ADR-001..ADR-012 (Python 3.12, SQLite repos, PyMuPDF, 1 proceso Qdrant, degradación honesta, Node local).
- **Archivos creados:** `AGENTS.md`, `.gitignore`, `.env.example`, `.factory/{VISION,SPEC,ARCHITECTURE,DATA_MODEL,API_CONTRACTS,SECURITY_MODEL,TEST_STRATEGY,PERFORMANCE,DECISIONS,RISK_REGISTER,SECURITY_AUDIT,ITERATION_LOG,TASKS}.md`.
- **Pruebas:** inspección de entorno con comandos reales (registrada arriba).
- **Resultado:** contratos SDD iniciales completos; backlog atómico listo.

---

## 2026-11-27 · FASE 1-2 · @builder / @qa-verifier
- **Tareas:** T-002..T-011.
- **Implementación:** Settings Pydantic, logging JSON con redacción, SQLite WAL/FTS5 + migraciones 001/002, FastAPI con CSP/CORS/rate limit/Host/token admin, Qdrant local con UUIDv5 determinista y colecciones versionadas, embeddings Ollama + hash, outbox y reconciliación.
- **Pruebas:** `tests/unit/test_config.py`, `test_migrations.py`, `test_embeddings.py`, `tests/integration/test_indexing.py`, `tests/security/test_http_hardening.py`.
- **Salida real:** WAL/FK/FTS5 OK; `integrity_check=ok`; BM25/FTS sincronizados; colecciones aisladas; outbox reintentable; cabeceras y 429 verificados.
- **Errores corregidos:** dict.get con default evaluado (`TEXT_MIME[fmt]`), shadowing de `list` en mypy, tipos de middleware, IDs Qdrant no UUID.

## 2026-11-27 · FASE 3-4 · @builder / @qa-verifier
- **Tareas:** T-012..T-021.
- **Implementación:** validación magic bytes/ratio/XML, parsers PDF/EPUB/DOCX/TXT/MD, RapidOCR, assets SHA-256, chunking semántico, pipeline de 9 etapas, cola con leases/heartbeats/DLQ, watcher de inbox.
- **Pruebas:** `tests/e2e/test_formats.py` (6 formatos + OCR), `tests/security/test_file_security.py`, `test_chunking.py`, `test_parsers.py`, `test_queue.py`.
- **Salida real:** 6 formatos `READY`; OCR 1 página en ~4.7 s; reanudación sin repetir parsing; cancelación cooperativa; DLQ tras límite.
- **Errores corregidos:** capítulos duplicados por `level=0`, regex de entidades con saltos de línea, `IndexError` en candidatos vacíos, WAL lateral en backups.

## 2026-11-27 · FASE 5-7 · @builder / @qa-verifier
- **Tareas:** T-022..T-036.
- **Implementación:** cliente Ollama async con streaming, resource manager, reranker, extractor LLM/heurístico, resolución reversible, comunidades, crosslinks, análisis cruzado, resúmenes/glosario/topics, RRF, GraphRAG, citas, SSE.
- **Pruebas:** `test_rag.py`, `test_chat_stream.py`, `test_citation_tampering.py`, `test_insights.py`, `test_graph.py`, `test_entity_resolution.py`, `test_crosslink.py`, `test_master_index.py`.
- **Salida real:** respuestas con citas válidas; cita manipulada descartada; contradicción detectada con evidencia A/B; grafo y comunidades persistentes; SSE con retrieval/tokens/citations/done.
- **Errores corregidos:** orden de mensajes por `rowid` (timestamps con precisión de segundo), scope vacío que evadía el filtro, `_score` no asignado a chunks, consistentencia de prompts/citas.

## 2026-11-27 · FASE 8-9 · @builder / @ui-artisan / @qa-verifier
- **Tareas:** T-037..T-047.
- **Implementación:** métricas y benchmarks; frontend React 18 + TS + Vite + Tailwind + Cytoscape con 7 vistas, design tokens, estados loading/empty/error, chat SSE, visor, grafo, control, evaluación.
- **Pruebas:** `test_metrics.py`, `test_evaluation.py`, Vitest 13 tests, Playwright E2E.
- **Salida real:** build de producción OK; E2E completo verde en 4.3 s (ingesta → biblioteca → chat con citas → grafo → índice → control).
- **Errores corregidos:** imports de layout, tipos de Cytoscape (`StylesheetCSS`), fast-refresh del toast, reintentos de `expect.poll`, modo estricto de Playwright.

## 2026-11-27 · FASE 10-12 · @redteam-auditor / @qa-verifier / @architect
- **Tareas:** T-048..T-058.
- **Seguridad:** auditoría AppSec + pruebas adversariales; `pip-audit` 0; `npm audit` 0 high/critical; upgrades Pillow 13, pytest 9.2, vitest 5.1.2, react-router 7.18.7.
- **Backup/ops:** backup consistente con SQLite Backup API, manifiesto SHA-256, restore aislado verificado; scripts doctor/backup/restore/update/uninstall.
- **Documentación:** README profesional, 7 guías, capturas reales, informe final.
- **Verificación global:** `182 passed` backend, cobertura **82%**, `ruff`/`mypy` limpios, frontend typecheck/lint/build/vitest/E2E verdes.
- **Limitaciones:** sin Ollama/GPU en el entorno de referencia; modo hash/extractivo declarado; exFAT sin permisos POSIX. Documentadas en README y SECURITY_AUDIT.

---

## 2026-11-27 · ENTREGA · @architect
- **Tareas:** T-059, T-060.
- **Acciones:** informe final de 18 secciones; README profesional con capturas reales; push a GitHub.
- **Comando:** `git push -u origin main`
- **Salida real:** `* [new branch] main -> main`; rama `main` rastrea `origin/main`.
- **Resultado:** 60/60 tareas verificadas; repositorio publicado.

---

## Iteración 2026-11-27 — Hardening P0/P1 (SPEC-001..009)

**Estado inicial:** 182 tests PASS, cobertura 82%, sin auditoría de scope/SSRF/credenciales/sandbox.

### Cambios
1. `core/net.py` + validadores estrictos en `Settings` y `OllamaClient`.
2. Scope: fallback léxico, fallback BM25, barrera en memoria, vecinos y evidencia GraphRAG.
3. Rate limiter acotado con barrido/expulsión y `/system/security`.
4. Migración 003 + sesiones (cookie HttpOnly, CSRF, rotación, revocación, Origin).
5. Migración 004 + histórico de métricas y export ampliado.
6. Sandbox de parsers con rlimits/timeout/limpieza + límite de páginas PDF.
7. Weighted RRF + expansión parent-child con scope + rerank blindado.
8. Hash de fragmento en citas.
9. Métricas de evaluación de contexto/generación/citas.
10. Frontend sin localStorage + panel de postura de seguridad.

### Verificaciones ejecutadas
```text
$ cd backend && uv run ruff check .
All checks passed!
$ uv run mypy app
Success: no issues found in 90 source files
$ uv run pytest -q
269 passed, 1 warning
$ uv run pytest -q --cov=app
TOTAL 84%
$ uv run python tests/performance/bench_scale.py --sizes 1000 10000 50000 100000
1000: p95 3.67 ms · 10000: p95 23.62 ms · 50000: p95 104.6 ms · 100000: p95 208.56 ms
$ bash scripts/frontend.sh typecheck   # OK
$ bash scripts/frontend.sh lint        # OK
$ bash scripts/frontend.sh test        # 16 passed
$ bash scripts/frontend.sh build       # built in ~4.1 s
$ bash scripts/frontend.sh e2e         # 1 passed
$ uv run pip-audit                     # No known vulnerabilities
$ npm audit --audit-level=high         # 4 LOW (katex), 0 HIGH/CRITICAL
```

### Incidencias
- `uv sync` falla en exFAT al crear `.venv`; se usa `$HOME/.local/share/autorag-forge/venv` (ADR-001).
- `RLIMIT_AS=2048 MB` bloquea onnxruntime/OCR; default ajustado a 3072 MB tras medición.
- El sandbox rompía un test que monkeypatcheaba el parser en proceso: la suite usa `parser_sandbox_enabled=False` y el sandbox tiene pruebas dedicadas.
- El timeout de sandbox se calibró con OCR real (2.8 s con 3072 MB).

### Riesgos abiertos
R-20..R-27 (ver `RISK_REGISTER.md`); ninguno CRITICAL/HIGH.

---

## Iteración V3 — 2026-12-02

### Objetivo
Auditar el baseline real y evolucionar hacia 3.0 con correcciones verificables,
sin reescribir lo que funcionaba y sin declarar capacidades no demostradas.

### Cambios entregados (commits)
| Commit | Entrega |
|---|---|
| `ce9c544` | Citas: CIT inexistentes neutralizados + paridad normal/SSE |
| `f7aa5bb` | Claims atómicos con verificación niveles 1/2/3 |
| `ea15dba` | Auditoría, baseline, riesgos, deuda y compatibilidad |
| `d85ca9f` | SPEC sin referencias falsas + pruebas faltantes |
| `f3fbf80` | Query Planner adaptativo justificado |
| `07e87b4` | Parsers HTML/CSV/JSON/XML/XLSX/PPTX |
| `7214a1f` | Identidad 3.0.0 |
| `104e50f` | Model & Index Registry con rollback |
| `2b3874b` | Memoria con procedencia, TTL y auditoría |
| `4c1dfd1` | Panel de evidencia y plan en chat |
| `42fb76e` | Chunking adaptativo |
| `694876f` | Métricas de claims en evaluación |
| `3ef39d2` | SDK Python tipado |
| `b1601be` | SBOM CycloneDX local |
| `5aa77dc` | Supervisor multiagente con bloqueo por scope |
| `6e84b50` | Monitor de agentes en UI |
| `cf990fa` | Grafo temporal (`as_of`, historial, validez) |
| `16dc8e4` | Watcher cubre todos los formatos |
| `bdc6129` | Pruebas de EventBus y WebSocket |
| `63f8861` | Pruebas de CLI de backup |
| `2881ac6` | UI de corte temporal e historial |

### Verificación ejecutada
```text
backend: 408 passed · ruff OK · mypy OK (103 módulos)
frontend: typecheck OK · eslint OK · 30 Vitest PASS · build OK · E2E 1 PASS (7,2 s)
SPEC: 0 referencias de verificación no resolubles
migraciones: 001..008 aplicadas e idempotentes
```

### Brechas declaradas
- Cobertura global 86 % (< 90 %).
- Nivel 3 de claims es léxico, no NLI.
- Contradicciones temporales semánticas y Agent routing por rol pendientes.
- Sin cifrado en reposo.

---

## Iteración V4 — Corrección P0/P1 y gobernanza (2026-12-04)

### Objetivo
Cerrar las brechas P0/P1 detectadas en la auditoría forense sin reescribir lo
que ya funcionaba: citas, claims, reindexación, outbox, embeddings y sandbox.

### Cambios entregados
| Área | Cambio | Evidencia |
|---|---|---|
| Citas | `CitationVerificationResult`, verificación de fuente/hash/extracto/página/sección/scope, motivos de rechazo | 19 unit + 4 integration |
| Persistencia | Migración 009: `chunk_hash`, `doc_sha256`, `doc_version`, `source`, `verification_json` | Revalidación histórica |
| Claims | `support_status`, contradicción por polaridad/año, segunda evaluación bigramas, umbrales configurables | 16 pruebas |
| Reindexación | Swap transaccional, `chunk_history`, rollback y poda | 3 unit + 1 E2E |
| Outbox | Idempotencia, leases, backoff con jitter, DLQ, recuperación de leases | 6 pruebas |
| Embeddings | Validación de cardinalidad, dimensión, NaN/infinito, norma; digest en payload | 10 pruebas |
| Sandbox | `AUTORAG_ALLOW_UNSAFE_PARSER` obligatorio para desactivarlo | 1 prueba |
| UI | Tipos de verificación, estados canónicos y citas rechazadas con motivo | 31 Vitest |
| Dependencias | `cross-spawn` crítico corregido; 4 LOW KaTeX aceptadas | `npm audit` |

### Verificación ejecutada
```text
backend: 458 passed (baseline 408 + 50 nuevas)
frontend: typecheck OK · eslint OK · 31 Vitest PASS · build OK
ruff/mypy: limpios
pip-audit: 0 vulnerabilidades
npm audit: 0 critical / 0 high / 4 low
```

### Brechas que permanecen
- Cobertura global medida < 90 %.
- IDs AC duplicados y referencias históricas de TASKS.
- Benchmarks > 100k chunks no ejecutados.
- NLI real, audio/vídeo y contradicciones temporales semánticas pendientes.
- Release: `CONDITIONAL` (ver `RELEASE_READINESS.md`).
