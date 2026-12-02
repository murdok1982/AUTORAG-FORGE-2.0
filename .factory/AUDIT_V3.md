# AUDIT V3 — AUTORAG-FORGE 2.0 → 3.0

- **Fecha:** 2026-12-02
- **Alcance:** repositorio completo (`backend/`, `frontend/`, `scripts/`, `.factory/`, `docs/`).
- **Método:** lectura de contratos y motores, ejecución real de la suite, `ruff`,
  `mypy`, medición de cobertura, contraste de cada `Verification Test` de
  `SPEC.md` contra el árbol de tests real, e inspección de las rutas de citas,
  scope, streaming y persistencia.
- **Regla aplicada:** el README y los contadores de `TASKS.md` **no** se aceptan
  como prueba. Solo se marca verificado lo ejecutado en esta auditoría.

## 0. Evidencia de baseline (ejecutada)

| Comprobación | Comando | Resultado |
|---|---|---|
| Suite backend | `cd backend && uv run pytest -q` | **269 passed** (baseline previo a cambios) |
| Lint backend | `uv run ruff check .` | **All checks passed** |
| Tipos backend | `uv run mypy app` | **Success: no issues found in 90 source files** |
| Cobertura backend | `uv run pytest --cov=app` | **83 % total** (6795 stmts, 1156 miss) |
| Suite backend tras correcciones V3 | `uv run pytest -q` | **287 passed** |
| Backlog | `TASKS.md` | 70 `[x]`, 0 `[~]`, 5 `[ ]`, 0 `[B]`, 0 `[!]` |

> El frontend se verificó por separado (ver `BASELINE.md`); el estado del
> entorno exige Node local en ext4 y `node_modules` fuera del repositorio.

## 1. Clasificación de capacidades

Estados usados: **IMPLEMENTED** (código conectado), **TESTED** (prueba
automatizada ejecutada), **VERIFIED** (prueba + inspección independiente),
**PARTIALLY_IMPLEMENTED**, **NOT_IMPLEMENTED**, **BLOCKED**, **NOT_APPLICABLE**.

| Capacidad | Estado | Evidencia / brecha |
|---|---|---|
| Ingesta PDF/EPUB/DOCX/TXT/MD | VERIFIED | `tests/e2e/test_formats.py`, `tests/unit/test_parsers.py` |
| OCR selectivo | TESTED | `tests/e2e/test_formats.py::test_scanned_pdf_ocr` (depende de RapidOCR instalado) |
| Formatos estructurados | **IMPLEMENTED + TESTED (V3)** | HTML/CSV/JSON/XML/XLSX/PPTX; 16 pruebas; detección por contenido |
| Sandbox de parsers | VERIFIED | `tests/security/test_parser_sandbox.py` |
| SQLite WAL + FTS5 + migraciones | VERIFIED | `tests/unit/test_migrations.py` |
| Qdrant local + versionado de colecciones | TESTED | `tests/integration/test_indexing.py` |
| Outbox + reconciliación | TESTED | `test_outbox_flush_and_reconcile` |
| Cola, leases, DLQ, cancelación | VERIFIED | `tests/integration/test_queue.py` |
| Grafo, entidades, comunidades, merges | TESTED | `tests/integration/test_graph.py`, `test_entity_resolution.py` |
| GraphRAG 2 saltos con scope | TESTED | `tests/integration/test_rag.py::test_graph_synthesis_expands_entities` |
| RAG híbrido BM25+vector+RRF | VERIFIED | `test_rag.py`, `test_rrf.py`, `test_retrieval_fusion.py` |
| Citas con hash de fragmento | VERIFIED | `test_citations.py`, `test_citation_tampering.py` |
| Scope hermético multi-ruta | TESTED | `tests/security/test_scope_isolation.py` (5 vectores) |
| SSE | TESTED | `test_chat_stream.py`, `test_citation_parity.py` |
| Evaluación RAG | TESTED | `tests/unit/test_metrics.py`, `tests/integration/test_evaluation.py` |
| Backup/restore | VERIFIED | `tests/integration/test_backup.py` |
| Frontend 7 vistas | PARTIALLY_IMPLEMENTED | Build y Vitest existentes; verificación en `BASELINE.md` |
| Claim-level reasoning | **IMPLEMENTED + TESTED (V3)** | `app/rag/claims.py`, `tests/unit/test_claims.py` (10 pruebas) |
| Query Planner adaptativo | **IMPLEMENTED + TESTED (V3)** | `app/rag/planner.py`; 12 pruebas; plan visible en query y SSE |
| Chunking adaptativo | **IMPLEMENTED + TESTED (V3)** | `pipeline/chunking_policy.py`; 6 perfiles; 8 pruebas |
| Orquestador multiagente | **IMPLEMENTED + TESTED (V3)** | `rag/agents.py`; 6 agentes y bloqueo por scope; 9 pruebas |
| SDK Python | **IMPLEMENTED + TESTED (V3)** | `app/sdk/client.py`; 6 pruebas |
| SBOM | **IMPLEMENTED + TESTED (V3)** | `security/sbom.py`; 6 pruebas |
| NLI / cross-encoder real | **NOT_IMPLEMENTED** | No hay modelo NLI local; el nivel 3 es léxico y se declara |
| Multimodal VLM | PARTIALLY_IMPLEMENTED | Ruta VLM opcional existe; no hay corpus VLM verificable en este entorno |
| Memoria de conocimiento (Engine 10) | **IMPLEMENTED + TESTED (V3)** | `knowledge_memory` + TTL + auditoría; 10 pruebas; no se usa como evidencia |
| Model/Index Registry (Engine 12) | **IMPLEMENTED + TESTED (V3)** | `artifact_registry` + activación/rollback; 9 pruebas |
| Resource Intelligence (Engine 11) | PARTIALLY_IMPLEMENTED | Perfiles y backpressure; benchmarks hasta 100k, no 250k/500k/1M |

## 2. Hallazgos críticos (Fase 0 → 1)

### A-01 — `filter_cited()` permitía sobrevivir a CIT inexistentes (CRITICAL, corregido)

- **Síntoma:** un marcador `[CIT-999]` no presente en la lista de citas se
  ignoraba en la selección pero **permanecía en el texto**. Además, cuando no
  se seleccionaba ninguna cita válida, la función devolvía **todas** las citas
  recuperadas (`selected or citations`), adjuntando fuentes no citadas como
  sustituto de una cita fabricada.
- **Impacto:** una alucinación de cita quedaba visible y podía asociarse a
  fuentes arbitrarias; rompe AC-23 y el mandato de integridad de citas.
- **Corrección:** `ce9c544`. `filter_cited` neutraliza todo marcador no
  verificado, no sustituye por citas arbitrarias, normaliza `CIT-\d{1,6}` y
  resuelve `cit-1 == CIT-001`.
- **Pruebas:** `test_filter_cited_drops_unknown_marker_without_invalid_list`,
  `test_filter_cited_never_returns_invalid_citation`, `test_citation_parity`.

### A-02 — Divergencia de validación entre consulta normal y SSE (HIGH, corregido)

- **Síntoma:** `query()` y `stream()` duplicaban el post-proceso; el mensaje
  persistido por SSE omitía `invalid_citations` y los mensajes de limitación
  diferían.
- **Corrección:** `ce9c544`. Post-proceso único `RagService._finalize()`
  compartido por ambas rutas; se persisten `invalid_citations`, `claims` y
  `claim_summary` en `messages.meta_json`.
- **Prueba:** `tests/integration/test_citation_parity.py` compara ambas rutas
  con un LLM simulado que emite un marcador fabricado.

### A-03 — Ausencia de verificación de respaldo semántico (HIGH, implementado en V3)

- **Síntoma:** la confianza se limitaba a integridad de cita; no existía
  verificación por afirmación ni distinción entre hecho, inferencia e
  hipótesis.
- **Corrección:** `f7aa5bb`. `app/rag/claims.py` con niveles 1/2/3, tipos de
  claim, estado explícito y resumen de cobertura. El nivel 3 es
  `lexical_overlap` y así se declara; **no** se presenta como NLI.
- **Prueba:** `tests/unit/test_claims.py` (10 casos).

### A-04 — `/citations/validate` reimplementaba la validación (MEDIUM, corregido)

- **Síntoma:** el endpoint comprobaba subcadena y doc, pero **no** verificaba
  hash de fragmento ni rangos de página, divergiendo de `validate_citation`.
- **Corrección:** `ce9c544`. El endpoint construye `Citation` y delega en
  `validate_citation`.

### A-05 — Referencias de verificación inexistentes en SPEC.md (HIGH, SDD)

- **Síntoma:** 28 de 43 referencias `*Verification Test:*` no resolvían a un
  archivo o función existente.
- **Ejemplos:** `tests/integration/test_ollama_degradation.py` (archivo
  inexistente), `test_conversations.py` (inexistente),
  `test_pdf_digital` (real en `tests/unit/test_parsers.py`, no en `e2e/`),
  comandos de shell usados como nombre de test.
- **Consecuencia:** los `[x]` de `SPEC.md` no eran verificables tal como se
  citan. Debe corregirse la referencia o añadirse la prueba real.
- **Corrección (`V3-004`):** se corrigieron las 43 referencias y se añadieron
  las pruebas faltantes reales: `test_conversations.py` (6),
  `test_ollama_degradation.py` (3), `test_graph_provenance_is_preserved`,
  `test_reindex_is_idempotent` y `sanitize.test.ts` (4).
- **Verificación:** script de contraste archivo/función → **0 no resolubles**;
  suite **298 PASS**. **Estado: RESUELTO.**

### A-06 — Cobertura insuficiente en módulos críticos (MEDIUM)

- `app/rag/citations.py` 58 %, `app/rag/service.py` 76 %,
  `app/llm/ollama.py` 63 %, `app/llm/rerank.py` 58 %,
  `app/pipeline/watcher.py` 26 %, `app/ingestion/parser_worker.py` 0 %,
  `app/backup/cli.py` 0 %, `app/api/ws.py` 28 %.
- Las correcciones V3 elevan `citations.py` (nuevas ramas cubiertas) y
  `claims.py` (10 pruebas). El objetivo 90 % global sigue **no alcanzado**.

### A-07 — `TASKS.md` sin tareas V3 (MEDIUM)

- El backlog no contiene aún los 12 motores ni las fases V3; los 5 pendientes
  son los documentados como bloqueados/limitados. No hay contadores manuales
  falsos, pero el backlog no refleja el alcance V3.

## 3. Auditoría de invariantes de seguridad

| Invariante | Resultado | Evidencia |
|---|---|---|
| Scope en SQLite/FTS5 | OK | `chunks.bm25(doc_ids=…)`, filtro en SQL |
| Scope en fallback léxico | OK | `_lexical_fallback` añade `doc_id IN` |
| Scope en Qdrant | OK | `vector.search(..., doc_ids=…)` + segunda barrera `_apply_scope` |
| Scope en vecinos | OK | `_expand_neighbors` valida `doc_id` |
| Scope en grafo | OK | aristas y chunks de grafo filtrados por `scope_ids` |
| Scope en rerank | OK | solo reordena IDs autorizados |
| Scope en citas | OK | citas construidas desde chunks ya filtrados |
| Citas inexistentes | **Corregido V3** | A-01 |
| Hash de fragmento | OK | SHA-256 en `validate_citation` |
| SSRF en `OLLAMA_BASE_URL` | OK | `urlsplit` + `ipaddress` |
| Path traversal | OK | `safe_join` + resolución dentro de `storage/` |
| Prompt injection | OK | contexto delimitado, sin herramientas |
| Secretos en logs | OK | redacción probada |

## 4. Conclusión de fase

El sistema tiene una base real y probada (287 pruebas, lint y tipos limpios),
pero **no cumple aún** el Definition of Done de 3.0:

- No existen los motores 04 (planner), 08 ampliado, 10, 11 completo ni 12.
- `SPEC.md` contiene referencias de verificación no resolubles (A-05).
- Cobertura global 83 % < 90 %.
- Claims implementados, pero el nivel 3 no es NLI (declarado, no simulado).

La Fase 1 (normalización SDD) y la Fase 2 (integridad de citas y claims) están
iniciadas con evidencia ejecutable. Las fases siguientes requieren tareas
atómicas nuevas en `TASKS.md`.
