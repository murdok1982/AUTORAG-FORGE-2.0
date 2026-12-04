# BASELINE AUDIT — AUTORAG-FORGE 3.0

- **Fecha:** 2026-12-04
- **Commit de partida:** `4f7c46f`
- **Rama:** `hardening/security-p0-p1`
- **Alcance:** repositorio completo (`backend/`, `frontend/`, `scripts/`, `.factory/`, `docs/`).
- **Regla:** solo se considera verificado lo ejecutado en esta auditoría. Los
  contadores de `TASKS.md` y las afirmaciones del README no son evidencia.

## 1. Evidencia ejecutada

| Comprobación | Comando | Resultado |
|---|---|---|
| Suite backend (baseline) | `cd backend && uv run pytest -q` | **408 passed**, 1 warning, 140,25 s |
| Lint backend | `uv run ruff check .` | All checks passed |
| Tipos backend | `uv run mypy app` | Success: 103 source files |
| Cobertura (con cambios en curso) | `uv run pytest --cov=app` | **85 %** (8237 stmts, 1265 miss) |
| Frontend typecheck | `bash scripts/frontend.sh typecheck` | PASS |
| Frontend lint | `bash scripts/frontend.sh lint` | PASS |
| Frontend unit | `bash scripts/frontend.sh test` | **30 passed / 9 files** |
| Frontend build | `bash scripts/frontend.sh build` | PASS (8,65 s) |

> La primera medición (85 %) se tomó durante la iteración 1/2, antes de añadir
> todas las pruebas. La medición final de V4 es la siguiente:

| Comprobación final V4 | Comando | Resultado |
|---|---|---|
| Suite backend | `cd backend && uv run pytest -q` | **459 passed**, 1 warning, 213,12 s |
| Cobertura | `uv run pytest --cov=app` | **87 %** (8533 stmts, 1133 miss) |
| `rag/citations.py` | coverage | **90 %** |
| `rag/claims.py` | coverage | **98 %** |
| `vector/validation.py` | coverage | **94 %** |
| `pipeline/indexing.py` | coverage | **89 %** |
| Frontend unit | `bash scripts/frontend.sh test` | **31 passed / 9 files** |
| `pip-audit` | `uv run pip-audit` | 0 vulnerabilidades |
| `npm audit` | `npm audit --audit-level=high` | 0 critical / 0 high / 4 low |

> 87 % < 90 %: la brecha se declara y no se rebaja el objetivo.

## 2. Hallazgos P0 (bloqueantes de integridad/seguridad)

### P0-01 — Verificación de citas incompleta (CORREGIDO en Iteración 1)

- **Síntoma:** `validate_citation` omitía la comprobación de hash cuando el
  chunk no tenía un SHA-256 válido; no existía contrato de rechazo, ni
  validación de scope, versión, fuente o sección; la ruta `/citations/validate`
  no persistía el hash.
- **Impacto:** una cita sin hash podía considerarse válida; no había evidencia
  estructurada del motivo de rechazo; una cita histórica no podía revalidarse
  contra el hash declarado.
- **Corrección:** `CitationVerificationResult`, `verify_citation`, `verify_all`,
  migración `009_citation_integrity`, persistencia de `chunk_hash`,
  `doc_sha256`, `doc_version`, `source` y `verification_json`; API con scope y
  motivos de rechazo.
- **Pruebas:** `tests/unit/test_citation_verification.py` (19 casos),
  `tests/integration/test_citation_provenance.py` (4 casos).

### P0-02 — Reindexación destructiva (CORREGIDO en Iteración 2)

- **Síntoma:** `_stage_chunk` ejecutaba `DELETE FROM chunks` y después insertaba
  en transacciones separadas. Una interrupción entre ambas dejaba el documento
  sin chunks consultables.
- **Impacto:** pérdida temporal de la generación activa; viola AC-09 y el
  requisito de activación atómica.
- **Corrección:** `ChunkRepository.replace_document` archiva la generación
  anterior en `chunk_history`, borra e inserta en una única transacción
  `BEGIN IMMEDIATE`; `documents.chunk_generation` versiona la generación activa;
  `rollback_generation` y `prune_history` permiten reversión y retención.
- **Pruebas:** `tests/unit/test_chunk_generations.py` (3 casos),
  `tests/integration/test_reindex_generations.py` (1 caso E2E).

### P0-03 — Outbox sin control de reintentos (CORREGIDO en Iteración 2)

- **Síntoma:** el outbox solo tenía `pending/failed/done`; `failed` se
  reintentaba inmediatamente en cada flush, sin leases, backoff, `max_attempts`
  ni DLQ.
- **Impacto:** un fallo persistente de Qdrant generaba un bucle de reintentos
  sin límite y bloqueaba la integridad del pipeline.
- **Corrección:** migración `010_outbox_resilience`; claim atómico con leases,
  `next_retry_at`, backoff exponencial con jitter, `max_attempts`, estado
  `dead`, `requeue_dead`, idempotencia por clave y orden por documento/generación.
- **Pruebas:** `tests/unit/test_outbox_resilience.py` (6 casos).

### P0-04 — Sandbox desactivable silenciosamente (CORREGIDO)

- **Síntoma:** `parser_sandbox_enabled=False` solo producía un warning; no había
  confirmación explícita.
- **Corrección:** `AUTORAG_ALLOW_UNSAFE_PARSER=true` es obligatorio para
  desactivarlo; la configuración falla en caso contrario.
- **Pruebas:** `tests/unit/test_config.py::test_disabling_parser_sandbox_requires_explicit_ack`.

## 3. Hallazgos P1 (alta prioridad)

### P1-01 — Validación de embeddings insuficiente (CORREGIDO)

- **Síntoma:** solo se comparaba la dimensión del primer vector; no se validaban
  cardinalidad, NaN, infinito, norma cero ni tipo numérico; el outbox podía
  escribir parcialmente.
- **Corrección:** `app/vector/validation.py`, validación por lote en
  `OllamaEmbedder` y `EmbeddingEngine`, validación completa en
  `VectorStore.upsert`, y bloqueo de escritura/borrado si el lote es inválido.
  El payload incluye modelo, versión, dimensión, digest y backend.
- **Pruebas:** `tests/unit/test_embedding_validation.py` (8 variantes),
  `tests/unit/test_embedding_batch_atomicity.py` (2 casos).

### P1-02 — Estados de claims incompletos (MEJORADO)

- **Síntoma:** no existían `SUPPORTED`, `PARTIALLY_SUPPORTED`, `CONTRADICTED`,
  `UNVERIFIED`; el nivel 3 era léxico y el generador era la única autoridad.
- **Corrección:** `support_status`, `contradictions`, `decision_log`,
  segunda evaluación por bigramas + similitud de secuencia, umbrales
  configurables y bloqueo de entrega si hay contradicción.
- **Límite declarado:** sigue sin ser NLI; la etiqueta
  `lexical_overlap+bigram` lo hace explícito.
- **Pruebas:** `tests/unit/test_claim_support.py` (5 casos) + suite de claims.

### P1-03 — Contradicciones documentales (PARCIAL)

- `TASKS.md`: 82 casillas `[x]` con `Estado: - [ ]` en tareas históricas.
- `SPEC.md`: IDs `AC-39..AC-43` duplicados.
- `TASKS.md` referencia 13 archivos inexistentes.
- `AUDIT_V3.md` registra 287 PASS; `BASELINE.md`/`FINAL_REPORT.md` declaran 408.
- **Acción:** documentado en `CURRENT_STATE.md` y `TRACEABILITY_MATRIX.md`; la
  corrección de IDs y referencias se planifica como tarea V4.

### P1-04 — Cobertura 85 % (< 90 %) (ABIERTO)

- Módulos críticos con cobertura baja: `llm/ollama.py` 63 %, `llm/rerank.py`
  58 %, `api/ws.py` 28 %, `backup/cli.py` 0 %, `ingestion/parser_worker.py` 0 %.
- No se sube el umbral ni se declara cumplido.

### P1-05 — Multimodal y multiagente incompletos (DECLARADO)

- No hay ingesta de audio/vídeo; VLM depende de modelo local no verificable.
- El “multiagente” es un supervisor determinista, no agentes LLM con
  herramientas. Se mantiene declarado, no simulado.

## 4. Gates de calidad

| Gate | Criterio | Estado |
|---|---|---|
| QG-00 | Baseline reproducible | **PASS** (408 tests, lint, tipos, build) |
| QG-01 | Documentación SDD consistente | **FAIL** (contradicciones P1-03) |
| QG-02 | Integridad documental | PASS (hash, dedup, backup) |
| QG-03 | Citas verificables | **PASS con límite** (verificación canónica; NLI no implementado) |
| QG-04 | Scope isolation | PASS (5 vectores adversariales) |
| QG-05 | Sandbox documental | **PASS** (guardia de configuración + rlimit) |
| QG-06 | Outbox recuperable | **PASS** (leases/backoff/DLQ) |
| QG-07 | Reindexación atómica | **PASS** (swap transaccional + historial) |
| QG-08 | Recuperación híbrida | PASS (BM25+vector+RRF+scope) |
| QG-09 | GraphRAG con procedencia | PASS (2 saltos, procedencia) |
| QG-10 | Evaluación reproducible | PASS (métricas deterministas) |
| QG-11 | Seguridad AppSec | PASS local (0 CRITICAL/HIGH declarados; re-auditar) |
| QG-12 | Rendimiento medido | **PARCIAL** (hasta 100k; sin 250k/1M) |
| QG-13 | Frontend y API | PASS (30 Vitest, build) |
| QG-14 | Backup y recuperación | PASS |
| QG-15 | Release readiness | **CONDITIONAL** |

## 5. Decisión de fase

La Fase 0 queda cerrada con evidencia ejecutada. Las iteraciones 1 y 2 han
cerrado cuatro P0 y un P1. No se declara release de producción: quedan P1
documentales, cobertura < 90 %, rendimiento > 100k y auditoría de seguridad
final sobre el código nuevo.
