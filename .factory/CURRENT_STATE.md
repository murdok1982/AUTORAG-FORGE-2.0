# CURRENT STATE — AUTORAG-FORGE 3.0

- **Fecha de inspección:** 2026-12-04
- **Rama auditada:** `hardening/security-p0-p1`
- **Commit de partida:** `4f7c46f`
- **Método:** lectura del árbol real, contraste con `SPEC.md`/`TASKS.md`, ejecución de
  la suite y revisión de contratos. No se aceptan contadores de documentación como
  evidencia.
- **Regla:** `IMPLEMENTED != TESTED != VERIFIED != PRODUCTION READY`.

## 1. Inventario real

| Área | Artefactos | Observación |
|---|---|---|
| Backend | `backend/app/{api,core,db,vector,llm,ingestion,pipeline,graph,rag,evaluation,resources,backup,security,observability,sdk}` | Monolito modular; 12 motores declarados. |
| Migraciones | `001_init` … `008_temporal_graph` | Sin migración de generaciones de chunks ni de leases de outbox. |
| Tests backend | 7 suites (`unit`, `integration`, `security`, `e2e`, `performance`) | 408 pruebas declaradas; pendiente de ejecución propia. |
| Frontend | React 18 + TS + Vite + Tailwind + Cytoscape | 7 vistas; Evidence Explorer/Agent Monitor integrados en Chat. |
| Operación | `Makefile`, `scripts/*.sh`, backup/restore, doctor | Sin Docker; bind loopback por defecto. |
| Documentación | `.factory/`, `docs/`, `README.md` | Contiene contradicciones de estado y referencias obsoletas. |

## 2. Capacidades reales (inspección de código)

| Capacidad | Estado observado | Evidencia / límite |
|---|---|---|
| Ingesta PDF/EPUB/DOCX/TXT/MD | Implementada | `ingestion/parsers/*`, registro por contenido. |
| HTML/CSV/JSON/XML/XLSX/PPTX | Implementada | `ingestion/parsers/structured.py`. |
| OCR selectivo | Implementada (opcional) | `ingestion/ocr.py`; depende de RapidOCR. |
| Sandbox de parsers | Implementado | `ingestion/sandbox.py`; **puede desactivarse sin guardia de producción**. |
| SQLite WAL + FTS5 | Implementado | `db/connection.py`, migraciones y triggers. |
| Qdrant local versionado | Implementado | `vector/store.py`; colección por `model@dim`. |
| Outbox | **Básico** | Sin leases, idempotencia, backoff, `next_retry_at`, `max_attempts` ni DLQ. |
| Reindexación | **Destructiva** | `pipeline/runner.py::_stage_chunk` borra antes de insertar. |
| Validación de embeddings | **Parcial** | Solo compara la dimensión del primer vector; no valida lote, NaN, infinito ni norma. |
| Recuperación híbrida | Implementada | BM25 + vector + weighted RRF + rerank + vecinos + scope. |
| Query Planner | Implementado | `rag/planner.py`; perfiles heurísticos, sin sparse retrieval real. |
| GraphRAG | Implementado | Expansión a 2 saltos con filtro de scope. |
| Claims/entailment | **Parcial** | `rag/claims.py`; nivel 3 léxico declarado, sin NLI ni segunda evaluación independiente. |
| Citas verificables | **Parcial** | Hash de fragmento, pero hash ausente/inválido se omite y no hay contrato estructurado de rechazo. |
| Grafo temporal | Parcial | `as_of` e historial; sin detección semántica de contradicciones temporales. |
| Multimodal audio/vídeo | **No implementado** | Solo PDF/imágenes/OCR/VLM opcional. |
| Multiagente | Supervisor determinista | `rag/agents.py`; no es un orquestador LLM con herramientas. |
| Evaluación | Implementada | Métricas deterministas; sin juez LLM. |
| Backup/restore | Implementado | SQLite Backup API, manifiesto SHA-256, restore aislado. |
| SDK Python | Implementado | `sdk/client.py`, solo loopback. |
| Frontend | Implementado | 7 vistas; faltan Benchmark Comparison y Registry UI completas. |

## 3. Contradicciones documentales detectadas

1. **`TASKS.md`:** 82 casillas `[x]`, pero las tareas T-002…T-060 tienen
   simultáneamente `Estado: - [ ]`. El encabezado declara `82/92 (89,1 %)`.
2. **`TASKS.md`:** referencia archivos inexistentes:
   `app/vector/outbox.py`, `app/llm/vision.py`, `app/llm/models.py`,
   `app/llm/prompts.py`, `app/pipeline/stages.py`, `app/ingestion/validators.py`,
   `app/api/routes/conversations.py`, `app/api/routes/citations.py`,
   `tests/integration/test_pipeline.py`, `test_documents_api.py`,
   `test_summaries.py`, `test_watcher.py`, `tests/unit/test_ocr.py`.
3. **`SPEC.md`:** IDs `AC-39`, `AC-40`, `AC-41`, `AC-42`, `AC-43` se reutilizan
   para criterios distintos (claims vs backup, planner vs restore, etc.).
4. **`AUDIT_V3.md`:** tabla de evidencia registra `287 PASS` en la suite completa,
   mientras `BASELINE.md` y `FINAL_REPORT.md` declaran `408 PASS`.
5. **`TASKS.md` V3-007:** marcada `[x]` pero el propio texto dice “pendiente
   detección semántica de contradicciones temporales”.
6. **`TASKS.md` V3-014/V3-015:** marcadas `[~]` con funcionalidad parcial, pero el
   encabezado global no las descuenta del progreso.

## 4. Invariantes de seguridad observados (código)

| Invariante | Resultado | Evidencia |
|---|---|---|
| Scope en SQLite/FTS5 | Correcto | `ChunkRepository.bm25` filtra `doc_id IN`. |
| Scope en Qdrant | Correcto | `VectorStore.search` + segunda barrera `_apply_scope`. |
| Scope en fallback léxico | Correcto | `_lexical_fallback` filtra por `doc_id`. |
| Scope en vecinos/grafo | Correcto | Validación explícita de `doc_id`. |
| SSRF en Ollama | Correcto | `core/net.py` con `urlsplit` + `ipaddress`. |
| Path traversal | Correcto | `safe_join` + validación de symlinks. |
| Citas manipuladas | **Parcial** | Fallo detectado si el excerpt no existe; hash ausente se omite. |
| Sandbox desactivable | **Riesgo** | `parser_sandbox_enabled=False` solo registra un warning. |
| Outbox sin control de reintentos | **Riesgo** | Reintento inmediato indefinido; sin DLQ propia. |

## 5. Conclusión

El sistema tiene una base funcional amplia y varias garantías reales (scope,
SSRF, backup, sandbox, citas con hash). Sin embargo, **no cumple todavía** el
Definition of Done de 3.0 en cuatro áreas P0/P1:

1. Integridad de citas sin contrato explícito ni política estricta de hash.
2. Reindexación no atómica.
3. Outbox sin leases/backoff/DLQ.
4. Validación de embeddings incompleta.

Estas cuatro áreas son la primera iteración de corrección.

## 6. Estado tras la iteración V4 (2026-12-04)

| Brecha original | Estado actual | Evidencia |
|---|---|---|
| Citas sin contrato ni hash obligatorio | **Corregido** | `CitationVerificationResult`, `verify_citation`, migración 009, 23 pruebas |
| Claims sin estados canónicos ni segunda evaluación | **Corregido parcialmente** | `support_status`, contradicción, bigramas, umbrales; sin NLI |
| Reindexación destructiva | **Corregido** | `replace_document` transaccional, `chunk_history`, rollback |
| Outbox sin leases/backoff/DLQ | **Corregido** | migración 010, `claim`, backoff con jitter, `dead` |
| Embeddings sin validación completa | **Corregido** | `vector/validation.py`, lote atómico, digest |
| Sandbox desactivable en silencio | **Corregido** | `AUTORAG_ALLOW_UNSAFE_PARSER` |
| Dependencia `cross-spawn` crítica | **Corregido** | `npm audit`: 0 critical / 0 high |

Permanece abierto y declarado: cobertura < 90 %, IDs AC duplicados,
referencias históricas de `TASKS.md`, benchmarks > 100k, NLI real, audio/vídeo
y contradicciones temporales semánticas.
