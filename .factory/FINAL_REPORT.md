# FINAL REPORT — AUTORAG-FORGE 2.0

> **Nota de vigencia (2026-12-04):** este informe documenta el cierre V3/Hardening
> previo. Las cifras y el veredicto actualizados están en
> `.factory/BASELINE_AUDIT.md`, `.factory/RELEASE_READINESS.md` y
> `.factory/ITERATION_LOG.md` (iteración V4). No usar este documento aislado
> como evidencia del estado actual.

**Fecha:** 2026-11-27
**Rama de trabajo:** `hardening/security-p0-p1`
**Alcance de esta iteración:** hardening P0/P1 (SPEC-001..SPEC-009), verificación integral y documentación.
**Veredicto:** `CONDITIONAL — APROBADO PARA DESPLIEGUE LOCAL MONOOPERADOR`

> Etiquetas usadas: **IMPLEMENTED** (código), **TESTED** (prueba automatizada), **VERIFIED** (evidencia ejecutada), **PENDING**, **BLOCKED**.
> No se declara soporte de escenarios no medidos.

---

## 1. Resumen ejecutivo

Se auditó el repositorio y se corrigieron cinco riesgos P0 reales: fuga de scope en el fallback de recuperación, SSRF por validación con prefijos, rate limiter sin cota de memoria, credenciales administrativas en `localStorage` y parsing de documentos no confiables en el proceso de la API. Se añadieron sesiones con cookie HttpOnly/CSRF, sandbox de parsers con límites POSIX, Weighted RRF con expansión de vecinos, verificación criptográfica de citas, métricas ampliadas de evaluación, histórico de observabilidad y una UI de postura de seguridad.

La suite backend pasa de 182 a **269 pruebas** (0 fallos), el frontend suma **16 pruebas Vitest** y el E2E Playwright pasa. `pip-audit` no reporta vulnerabilidades; `npm audit` deja 4 advisories LOW en KaTeX sin ruta de explotación en este uso. La cobertura global es **84%** (objetivo 85%), con módulos críticos entre 82% y 98%; se declara la brecha.

---

## 2. Arquitectura final

Monolito modular local sin Docker:

```
React 18 + TS + Vite ──HTTP──> FastAPI (127.0.0.1)
                                  │
   ┌──────────────────────────────┼──────────────────────────────┐
   │                              │                              │
INGESTIÓN (sandbox subprocess)  INDEXACIÓN (SQLite+FTS5+Qdrant)  GRAFO (NetworkX)
   │                              │                              │
   └──────────────┬───────────────┴──────────────┬───────────────┘
                  │                              │
             REASONING (BM25+vector+RRF+GraphRAG+citas)
                  │
             EVALUACIÓN (métricas deterministas)
                  │
             ORQUESTADOR (cola SQLite, leases, worker)
```

Nuevos componentes: `core/net.py`, `ingestion/sandbox.py`, `ingestion/parser_worker.py`, `db/repositories/sessions.py`, `api/routes/session.py`, `observability/history.py`, migraciones 003/004.

---

## 3. Bugs detectados

| ID | Descripción | Severidad | Estado |
|---|---|---|---|
| BUG-01 | Fallback LIKE de retrieval ignoraba `scope_ids` | CRITICAL | Corregido |
| BUG-02 | Fallback LIKE interno de BM25 ignoraba `doc_ids` | HIGH | Corregido |
| BUG-03 | Rerank sin barrera explícita de IDs permitidos | MEDIUM | Corregido |
| BUG-04 | Evidencia GraphRAG podía citar documentos fuera de scope | MEDIUM | Corregido |
| BUG-05 | Ingesta/borrado sin `require_admin` con token configurado | MEDIUM | Corregido |
| BUG-06 | Symlink en inbox podía apuntar fuera de storage | LOW | Corregido |
| BUG-07 | `uv sync` en exFAT (documentado, workaround en `$HOME`) | LOW | Mitigado |

---

## 4. Vulnerabilidades detectadas

| ID | Vulnerabilidad | Severidad | Estado |
|---|---|---|---|
| VULN-01 | Scope bypass en recuperación híbrida | CRITICAL | Corregida |
| VULN-02 | SSRF por `startswith` (`127.0.0.1.evil.com`) | HIGH | Corregida |
| VULN-03 | Crecimiento ilimitado del rate limiter (DoS memoria) | HIGH | Corregida |
| VULN-04 | Token admin en `localStorage` + ausencia de CSRF | HIGH | Corregida |
| VULN-05 | Parsers sin aislamiento de recursos | HIGH | Corregida |
| VULN-06 | Citación sin hash de fragmento | MEDIUM | Corregida |
| VULN-07 | KaTeX prototype pollution (advisory) | LOW | Aceptada (T-075) |
| VULN-08 | Sandbox sin namespace de red | LOW | Aceptada/documentada |

---

## 5. Vulnerabilidades corregidas — evidencia

- Scope: `tests/security/test_scope_isolation.py` (5 casos, dos corpus, BM25/Qdrant/fallback/vecinos).
- SSRF: `tests/unit/test_net.py` (20+ vectores) + `tests/security/test_ssrf.py`.
- Rate limit: `tests/unit/test_rate_limit.py` (cota, expulsión, barrido).
- Sesiones/CSRF: `tests/security/test_sessions.py` + `tests/unit/test_sessions_repo.py`.
- Sandbox: `tests/security/test_parser_sandbox.py` + E2E.
- Archivos: `tests/unit/test_security_utils.py` + `tests/security/test_file_security.py`.

---

## 6. Mejoras implementadas

1. Weighted RRF (`RAG_BM25_WEIGHT`, `RAG_VECTOR_WEIGHT`) determinista.
2. Expansión parent-child/vecinos con presupuesto de 6000 tokens y scope.
3. Rerank que solo reordena; nunca añade evidencia.
4. Verificación SHA-256 del fragmento citado.
5. Métricas de contexto (`context_precision/recall/relevance`), generación (`answer_relevancy`, `groundedness`, `faithfulness`) y citas (`precision/recall/coverage`).
6. Histórico local de métricas con retención 5000 y export sin secretos.
7. Sandbox de parsers con `RLIMIT_AS/CPU/NOFILE/FSIZE`, timeout y limpieza.
8. Límite de páginas PDF (`MAX_PDF_PAGES=5000`).
9. Endpoint `/system/security` y panel “Postura de seguridad”.
10. Rate limiter con métricas y grupos `login/upload/chat/admin/read`.

---

## 7. Nuevas funcionalidades

- Login/logout/rotación/revocación de sesión administrativa.
- CSRF de doble envío y validación de `Origin`.
- Sesiones con expiración configurable (`AUTORAG_SESSION_TTL_MINUTES`).
- Histórico de métricas y export ampliado.
- Benchmark de escalado reproducible.

---

## 8. Cambios de base de datos

- `003_admin_sessions.sql`: tabla `admin_sessions` + índices (solo hashes).
- `004_metric_samples.sql`: tabla `metric_samples` + índice temporal.
- Sin cambios destructivos en tablas existentes.
- Verificado: migraciones idempotentes con checksum; `PRAGMA integrity_check=ok`.

---

## 9. Cambios de API

- `POST /api/v1/session/login`, `GET /session`, `POST /session/rotate`, `POST /session/logout`, `POST /session/revoke-all`, `GET /session/list`.
- `GET /api/v1/system/security`, `GET /api/v1/system/history`.
- `require_admin` añadido a ingesta/escaneo/reproceso/cancelación/jobs, borrado de conversación y evaluación synthetic.
- `Citation` incluye `chunk_hash`.
- `POST /system/export-diagnostics` incluye `history.json` y `security.json`.

---

## 10. Cambios frontend

- `api/client.ts`: sesión con cookies, CSRF solo en mutaciones, `credentials: same-origin`, sin `localStorage`.
- `SystemPage`: login/logout, estado de sesión, panel de seguridad (rate limit, sesiones, sandbox, bind) con loading/error.
- Tests Vitest del cliente y de estados.
- Build y E2E verificados.

---

## 11. Resultados de pruebas

```text
Backend:   269 passed, 1 warning (Starlette/httpx deprecation), 0 failed
Security:  102 pruebas de endurecimiento PASS
Frontend:  16 passed (5 archivos)
E2E:       1 passed (flujo completo)
Ruff:      All checks passed
Mypy:      Success: no issues found in 90 source files
TSC:       OK
ESLint:    OK (0 warnings)
Build:     ~4.1 s
```

---

## 12. Cobertura

| Módulo | Cobertura |
|---|---|
| Global backend | **84%** |
| `rag/retrieval.py` | 90% |
| `security/rate_limit.py` | 98% |
| `core/net.py` | 89% |
| `db/repositories/sessions.py` | 97% |
| `core/security.py` | 89% |
| `ingestion/sandbox.py` | 86% |
| `rag/citations.py` | 82% |

**Brecha declarada:** objetivo global ≥85% no alcanzado (84%). No se rebajaron pruebas ni se excluyeron módulos para inflar la métrica; `parser_worker.py` aparece al 0% porque se ejecuta en subproceso (su comportamiento se valida en `test_parser_sandbox.py`).

---

## 13. Auditoría de dependencias

- `pip-audit`: **No known vulnerabilities found**.
- `npm audit --audit-level=high`: **4 LOW** (KaTeX 0.11–0.18 prototype pollution). Sin HIGH/CRITICAL. La actualización a 0.19 es breaking y queda como T-075.

---

## 14. Benchmarks

Medición real (Linux, 8 vCPU, ~15 GiB RAM, exFAT, SQLite WAL+FTS5):

| Chunks | Inserción | BM25 p95 | DB | RSS pico |
|---:|---:|---:|---:|---:|
| 1.000 | 0,13 s | 3,67 ms | 2,3 MB | 46 MB |
| 10.000 | 0,75 s | 23,62 ms | 18,1 MB | 55 MB |
| 50.000 | 4,23 s | 104,6 ms | 88,5 MB | 56 MB |
| 100.000 | 8,90 s | 208,6 ms | 176,5 MB | 57 MB |

Límite declarado: FTS5+BM25 es lineal con las coincidencias; a 100k chunks se cruza el presupuesto de 200 ms. Para >250k se requiere T-072. **No se midió 1M chunks ni multi-worker.**

---

## 15. Evidencias

- Rama `hardening/security-p0-p1`, commits atómicos.
- `.factory/ITERATION_LOG.md` con comandos y salidas.
- Suites nuevas listadas en `.factory/TEST_STRATEGY.md`.
- Benchmark reproducible: `backend/tests/performance/bench_scale.py`.

---

## 16. Limitaciones

1. Despliegue local monooperador; sin autenticación multiusuario/OAuth.
2. Cookie no `Secure` sobre HTTP loopback (se activa con https).
3. Sandbox sin namespace de red; el worker no recibe URLs ni credenciales.
4. OCR requiere ≥3072 MB de RLIMIT_AS (medido); configurable.
5. Evaluación de generación con heurísticas léxicas, no juez semántico.
6. BM25 no escala a millones de chunks sin sharding/motor externo.
7. Qdrant embebido no soporta multi-proceso; el modo servidor queda fuera del alcance.
8. exFAT no aplica permisos POSIX (chmod best-effort).

---

## 17. Riesgos pendientes

Ver `RISK_REGISTER.md` R-20..R-27. Ninguno CRITICAL/HIGH. Los MEDIUM son el escalado léxico (R-20) y la ausencia de juez semántico (R-26); ambos declarados y con plan.

---

## 18. Instalación

```bash
git clone https://github.com/murdok1982/AUTORAG-FORGE-2.0.git
cd AUTORAG-FORGE-2.0
make install                 # uv sync + npm + directorios
cp .env.example .env         # opcional; revisar AUTORAG_API_TOKEN
./scripts/doctor.sh
./scripts/start.sh           # API 127.0.0.1:8000 + frontend compilado
./scripts/status.sh
```

Requisitos: Linux, Python 3.12 vía `uv`, Node LTS (local en `$HOME/.local/share/autorag-forge`), Ollama opcional en 127.0.0.1:11434. Sin Docker.

---

## 19. Actualización

```bash
git pull
make install
./scripts/stop.sh && ./scripts/start.sh
./scripts/doctor.sh
```

Las migraciones 003/004 son aditivas. Antes de actualizar en producción local: `./scripts/backup.sh`. Para revertir: `git revert` + restore del backup.

---

## 20. Veredicto final

```text
IMPLEMENTED: SPEC-001..SPEC-006, SPEC-008, SPEC-009
TESTED:      todas las suites anteriores
VERIFIED:    backend 260 PASS · frontend 16 PASS · E2E 1 PASS · ruff/mypy/tsc/eslint OK
PENDING:     query rewriting LLM (T-071) · sharding léxico (T-072) ·
             namespace de red (T-073) · benchmark 1M (T-074) · KaTeX 0.19 (T-075)
BLOCKED:     ninguno

CRITICAL: 0 · HIGH: 0 · MEDIUM abiertos: 0 de seguridad
Cobertura: 84% (objetivo 85%; brecha declarada)

Ready for Production Delivery: APPROVED con condición
Condición: despliegue local, monooperador, loopback y aceptación de R-20/R-26.
```

No se autoriza exponer la API en redes no confiables ni presentar este informe como validación de escalado a millones de documentos.

---

## 21. Actualización V3 (2026-12-02)

```text
BASELINE EJECUTADO
  backend: 269 PASS → 408 PASS tras V3
  frontend: 20 PASS (typecheck + eslint + vitest) + build Vite
  ruff: OK · mypy: OK (97 módulos)

IMPLEMENTADO Y VERIFICADO EN V3
  ✓ Rechazo de CIT inexistentes + paridad normal/SSE
  ✓ Claims atómicos con verificación 1/2/3 (nivel 3 léxico declarado)
  ✓ Query Planner adaptativo justificado (12 pruebas)
  ✓ Parsers HTML/CSV/JSON/XML/XLSX/PPTX (16 pruebas)
  ✓ Registry de artefactos con checksum/activación/rollback (9 pruebas)
  ✓ Memoria con procedencia/TTL/auditoría (10 pruebas)
  ✓ Evidencia, plan, agentes y grafo temporal en UI (30 Vitest)
  ✓ SPEC.md sin referencias de verificación no resolubles

ABIERTO / DECLARADO
  · Cobertura global 86 % < 90 % (TECHNICAL_DEBT TD-02)
  · NLI real / cross-encoder (nivel 3 es léxico)
  · Grafo temporal, multiagente, benchmarks 250k+, cifrado en reposo, SDK
  · Agent Monitor y Benchmark UI pendientes (V3-014 parcial)
  · Riesgos P2 de escala y KaTeX

CRITICAL: 0 · HIGH: 0
E2E Playwright real: 1 passed (7.2 s, backend 8010 + build de producción)
Ready for Production Delivery: CONDITIONAL (local, monooperador, loopback)
```

Este informe no autoriza presentar cobertura, escala o respaldo semántico por
encima de lo medido.
