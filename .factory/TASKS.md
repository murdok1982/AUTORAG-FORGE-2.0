# AUTONOMOUS EXECUTION BACKLOG

- **Project Name:** AutoRAG-Forge 3.0 (evolución incremental sobre 2.0)
- **Current Phase:** `PHASE 0/1 V3` (auditoría + normalización SDD)
- **Progress:** el contador histórico (`82/92`, 2026-12-02) **no se reutiliza**
  como evidencia: varias tareas tienen `[x]` y `Estado: - [ ]` a la vez. El
  estado válido es el de `BASELINE_AUDIT.md` y `TRACEABILITY_MATRIX.md`
  (auditoría 2026-12-04). Ver `PHASE V4` para las tareas nuevas.
- **Release:** `CONDITIONAL` (sin CRITICAL/HIGH abiertos; ver `RISK_REGISTER.md`)
- **State Legend:**
  - `- [ ]` Pending
  - `- [~]` In Progress
  - `- [x]` Verified Done (`@qa-verifier` aprobó build + tests + AC)
  - `- [!]` Blocked (3/3 reintentos — requiere `@architect`)

---

## PHASE 0: AUDITORÍA, CONTRATOS Y TOOLING

- [x] **T-001** Contratos SDD + inventario del entorno + git init.
  - **Prioridad:** P0 · **Dependencias:** — · **Agente:** @architect
  - **Archivos:** `AGENTS.md`, `.factory/*`, `.gitignore`, `.env.example`
  - **Descripción:** Crear los 13 contratos, ADRs, riesgos y backlog alineados con el prompt maestro.
  - **Criterios:** todos los archivos existen con secciones completas; entorno auditado con comandos reales.
  - **Verificación:** `ls .factory && git status --short`
  - **Resultado:** contratos creados; verificado por inspección de archivos.
  - **Estado:** `- [x]` · **Retries:** `0/3`

- [x] **T-002** Entorno Python 3.12 (`uv`), dependencias backend y Node local.
  - **Prioridad:** P0 · **Dependencias:** T-001 · **Agente:** @builder
  - **Archivos:** `backend/pyproject.toml`, `uv.lock`, `scripts/install.sh`, `tools/node`
  - **Descripción:** Fijar deps, sincronizar venv, instalar Node LTS local si falta.
  - **Criterios:** `uv sync` OK; `python -c "import fastapi,qdrant_client,fitz,ebooklib,docx,networkx"` OK; `node -v` OK.
  - **Verificación:** `cd backend && uv sync && uv run python -c "import fastapi,qdrant_client,fitz,ebooklib,docx,networkx"` y `tools/node/bin/node -v`
  - **Resultado:** uv sync Python 3.12.16; imports OK; Node v26.13.1 local; venv en ext4 por exFAT. uv sync OK (Python 3.12.16); imports fastapi/qdrant/fitz/ebooklib/docx/networkx/rapidocr OK; Node v26.13.1 local en ~/.local/share/autorag-forge/node. `.venv` en $HOME por exFAT sin symlinks (ADR-001).
  - **Estado:** `- [ ]` · **Retries:** `0/3`

---

## PHASE 1: FUNDACIÓN BACKEND

- [x] **T-003** Configuración tipada, rutas de almacenamiento y `.env` loader.
  - **Prioridad:** P0 · **Dependencias:** T-002 · **Agente:** @builder
  - **Archivos:** `backend/app/config.py`, `backend/app/__init__.py`
  - **Descripción:** Settings Pydantic con validadores, directorios absolutos, perfiles de recursos.
  - **Criterios:** variables inválidas fallan con mensaje claro; rutas creadas con permisos 0700.
  - **Verificación:** `uv run pytest tests/unit/test_config.py -q`
  - **Resultado:** Settings tipados y validados; test_config.py 7 casos. Settings tipados; test_config.py 7 casos OK. Rutas absolutas; validación de puerto y loopback Ollama.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-004** Logging estructurado con redacción + errores uniformes.
  - **Prioridad:** P0 · **Dependencias:** T-003 · **Agente:** @builder
  - **Archivos:** `backend/app/core/logging.py`, `backend/app/core/errors.py`
  - **Descripción:** JSON logs, rotación, redacción de secretos, AppError + handlers.
  - **Criterios:** token/authorization redactados; respuestas de error sin stack trace.
  - **Verificación:** `uv run pytest tests/security/test_log_redaction.py tests/integration/test_api_contract.py -q`
  - **Resultado:** Logging JSON con redacción y handlers uniformes; tests OK. JSON logging + redacción; test_log_redaction.py OK; handlers uniformes verificados en test_api_contract.py.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-005** SQLite WAL + migraciones versionadas + runner.
  - **Prioridad:** P0 · **Dependencias:** T-003 · **Agente:** @builder
  - **Archivos:** `backend/app/db/connection.py`, `migrate.py`, `migrations/001_init.sql`
  - **Descripción:** Conexión con FK, WAL, busy_timeout; migraciones con checksum; esquema completo.
  - **Criterios:** migración idempotente; `PRAGMA integrity_check` OK; tablas e índices creados.
  - **Verificación:** `uv run pytest tests/unit/test_migrations.py -q`
  - **Resultado:** Migraciones 001/002; WAL/FK/FTS5; integrity_check=ok. 001_init.sql aplicada; WAL/FK/FTS5 verificados; test_migrations.py 5 casos OK; integrity_check=ok.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-006** App FastAPI, lifespan, middleware de seguridad, health.
  - **Prioridad:** P0 · **Dependencias:** T-004,T-005 · **Agente:** @builder
  - **Archivos:** `backend/app/main.py`, `app/security/{headers,rate_limit}.py`, `app/api/routes/system.py`
  - **Descripción:** Factory, CORS, cabeceras, rate limit, lifespan DB/vector/worker, `/system/health`.
  - **Criterios:** `/api/v1/system/health` 200; cabeceras presentes; 429 tras límite.
  - **Verificación:** `uv run pytest tests/security/test_http_hardening.py -q`
  - **Resultado:** FastAPI + middlewares; health 200; CSP/XFO/rate limit/token admin verificados. App FastAPI arranca; /system/health=200; CSP/XFO/nosniff/rate limit/429/token admin verificados; test_http_hardening.py 5 casos OK.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-007** Makefile y scripts nativos base (`install/start/stop/status`).
  - **Prioridad:** P0 · **Dependencias:** T-006 · **Agente:** @builder
  - **Archivos:** `Makefile`, `scripts/{install,start,stop,status}.sh`
  - **Descripción:** Ejecución sin Docker, PID file, logs, bind local.
  - **Criterios:** `start.sh` levanta; `status.sh` informa; `stop.sh` detiene limpio.
  - **Verificación:** `bash -n scripts/*.sh && ./scripts/start.sh && ./scripts/status.sh && ./scripts/stop.sh`
  - **Resultado:** scripts start/status/stop ejecutados; API en 127.0.0.1 y parada limpia. start.sh/status.sh/stop.sh ejecutados: API lista en 127.0.0.1:8000, health=degraded (Ollama ausente, worker disabled), parada limpia.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

---

## PHASE 2: PERSISTENCIA E INDEXACIÓN

- [x] **T-008** Repositorios de documentos/chunks/FTS5 con BM25.
  - **Prioridad:** P0 · **Dependencias:** T-005 · **Agente:** @builder
  - **Archivos:** `backend/app/db/repositories/{documents,chunks}.py`
  - **Descripción:** CRUD transaccional, sincronización FTS5, búsqueda BM25 con filtros.
  - **Criterios:** insert/delete sincronizan FTS; BM25 ordena por relevancia.
  - **Verificación:** `uv run pytest tests/integration/test_indexing.py::test_fts_sync -q`
  - **Resultado:** FTS5 sincronizado por triggers; BM25 con filtros y orden determinista (test_indexing).
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-009** Vector store Qdrant local con versionado de colecciones.
  - **Prioridad:** P0 · **Dependencias:** T-005 · **Agente:** @builder
  - **Archivos:** `backend/app/vector/store.py`, `app/vector/versioning.py`
  - **Descripción:** upsert/search/delete deterministas, metadatos, creación/activación/rollback.
  - **Criterios:** colección por `model@dim`; cambio de dimensión no destruye la anterior.
  - **Verificación:** `uv run pytest tests/integration/test_indexing.py::test_collection_versioning -q`
  - **Resultado:** Colecciones Qdrant aisladas por versión/dim; activación y rollback verificados.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-010** Embeddings (Ollama + fallback determinista) y batching.
  - **Prioridad:** P0 · **Dependencias:** T-009 · **Agente:** @builder
  - **Archivos:** `backend/app/vector/embeddings.py`
  - **Descripción:** Interfaz Embedder, bge-m3/nomic, HashingEmbedder 512d, lotes y métricas.
  - **Criterios:** determinismo del fallback; dim declarada; sin cambio silencioso de modelo.
  - **Verificación:** `uv run pytest tests/unit/test_embeddings.py -q`
  - **Resultado:** HashingEmbedder determinista/L2 y OllamaEmbedder con batching (test_embeddings).
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-011** Outbox pattern + reconciliación SQLite↔Qdrant↔FTS5.
  - **Prioridad:** P0 · **Dependencias:** T-008,T-009 · **Agente:** @builder
  - **Archivos:** `backend/app/vector/outbox.py`, `app/api/routes/maintenance.py`
  - **Descripción:** Operaciones pendientes idempotentes, reintentos, reconciliación e integridad.
  - **Criterios:** fallo simulado se reintenta sin duplicar; reporte de integridad correcto.
  - **Verificación:** `uv run pytest tests/integration/test_indexing.py::test_outbox_reconciliation -q`
  - **Resultado:** Outbox upsert/delete/reconcile; FTS rebuild y consistencia (test_indexing).
  - **Estado:** `- [ ]` · **Retries:** `0/3`

---

## PHASE 3: INGESTION ENGINE

- [x] **T-012** Validación de archivos: magic bytes, tamaño, ratio, sanitización, SHA-256.
  - **Prioridad:** P0 · **Dependencias:** T-005 · **Agente:** @builder
  - **Archivos:** `backend/app/ingestion/validators.py`, `app/core/security.py`
  - **Descripción:** Detección real de formato, copia inmutable, dedup, anti traversal/zip bomb.
  - **Criterios:** rechazos 415/413/422; sin escritura fuera de storage; permisos 0400/0600.
  - **Verificación:** `uv run pytest tests/security/test_file_security.py -q`
  - **Resultado:** 8 pruebas de seguridad de archivos: traversal, magic bytes, ZIP bomb, XXE, tamaño. tests/security/test_file_security.py 8 casos OK (traversal, magic bytes, zip bomb, XML, TLD, ruta contenida).
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-013** Parser PDF (texto, tablas, imágenes, jerarquía) con PyMuPDF.
  - **Prioridad:** P0 · **Dependencias:** T-012 · **Agente:** @builder
  - **Archivos:** `backend/app/ingestion/parsers/pdf.py`, `base.py`, `registry.py`
  - **Descripción:** Bloques por página con bbox, detección de páginas sin texto, metadata.
  - **Criterios:** PDF digital conserva páginas/encabezados/tablas; parser registrado por magic bytes.
  - **Verificación:** `uv run pytest tests/unit/test_parsers.py::test_pdf -q`
  - **Resultado:** PDF 3 páginas con título, autor, headings y bloques por página. PDF digital parseado: 3 páginas, título/autor, encabezados y bloques por página (test_parsers.py::test_pdf_digital).
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-014** OCR selectivo con RapidOCR + confianza y procedencia.
  - **Prioridad:** P0 · **Dependencias:** T-013 · **Agente:** @builder
  - **Archivos:** `backend/app/ingestion/ocr.py`
  - **Descripción:** Render de página, OCR solo si texto insuficiente, confianza media, idioma.
  - **Criterios:** PDF escaneado produce texto OCR; páginas con texto no pasan por OCR.
  - **Verificación:** `uv run pytest tests/unit/test_ocr.py tests/e2e/test_formats.py::test_pdf_scanned_ocr -q`
  - **Resultado:** RapidOCR sobre PDF escaneado: 1 página, ~4.7 s, confianza y warnings. OCR RapidOCR sobre scanned.pdf: 1 página, texto extraído en 4.7s, warnings OCR y ocr_pages=1 (e2e::test_scanned_pdf_ocr).
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-015** Parsers EPUB, DOCX, TXT y Markdown.
  - **Prioridad:** P0 · **Dependencias:** T-012 · **Agente:** @builder
  - **Archivos:** `backend/app/ingestion/parsers/{epub,docx,text,markdown}.py`
  - **Descripción:** Metadatos, capítulos, tablas, codificación y encabezados.
  - **Criterios:** los 4 formatos generan bloques con estructura y metadatos correctos.
  - **Verificación:** `uv run pytest tests/unit/test_parsers.py -q`
  - **Resultado:** EPUB/DOCX/TXT/MD con metadatos, tablas, fórmulas y jerarquía. EPUB/DOCX/TXT/MD parseados con metadatos, tablas y jerarquía (test_parsers.py 5 casos).
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-016** Assets multimodales por SHA-256 y VLM opcional.
  - **Prioridad:** P1 · **Dependencias:** T-013 · **Agente:** @builder
  - **Archivos:** `backend/app/ingestion/assets.py`, `app/llm/vision.py`
  - **Descripción:** Extraer figuras, deduplicar, OCR de respaldo, descripción VLM si existe.
  - **Criterios:** assets en `storage/assets/<sha>/`; VLM off conserva imagen y lo declara.
  - **Verificación:** `uv run pytest tests/unit/test_assets.py -q`
  - **Resultado:** Assets por SHA-256, deduplicación, resolución validada y detección de manipulación.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-017** Chunking semántico con procedencia completa.
  - **Prioridad:** P0 · **Dependencias:** T-013,T-015 · **Agente:** @builder
  - **Archivos:** `backend/app/pipeline/chunking.py`
  - **Descripción:** Capítulo/sección/párrafo/tabla/fórmula/figura, ventana con solape, IDs deterministas.
  - **Criterios:** todos los campos exigidos; tablas/fórmulas indivisibles; tokens estimados.
  - **Verificación:** `uv run pytest tests/unit/test_chunking.py -q`
  - **Resultado:** Chunker semántico: procedencia, tablas/fórmulas indivisibles, solape e IDs deterministas. test_chunking.py 8 casos OK: procedencia, tablas/fórmulas indivisibles, solape, IDs deterministas, capítulos.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-018** Pipeline de 9 etapas idempotente y reanudable.
  - **Prioridad:** P0 · **Dependencias:** T-011,T-017 · **Agente:** @builder
  - **Archivos:** `backend/app/pipeline/{stages,runner}.py`
  - **Descripción:** VALIDATE→PARSE→CHUNK→INDEX→CROSSLINK→GRAPH→SUMMARIZE→CROSS_ANALYZE→MASTER_INDEX.
  - **Criterios:** cada etapa registra checkpoint/versión; reejecutar no duplica; READY solo con integridad.
  - **Verificación:** `uv run pytest tests/integration/test_pipeline.py -q`
  - **Resultado:** Pipeline 9 etapas READY en 6 formatos; integridad SQLite=FTS=Qdrant, outbox=0. Pipeline 9 etapas READY para 6 formatos; integridad FTS=SQLite=Qdrant y outbox=0 (e2e/test_formats.py).
  - **Estado:** `- [ ]` · **Retries:** `0/3`

---

## PHASE 4: WORKERS Y RESILIENCIA

- [x] **T-019** Cola SQLite transaccional con prioridad, leases y heartbeats.
  - **Prioridad:** P0 · **Dependencias:** T-005 · **Agente:** @builder
  - **Archivos:** `backend/app/db/repositories/jobs.py`, `app/pipeline/worker.py`
  - **Descripción:** claim atómico, heartbeat, recuperación de leases, backoff, semáforos.
  - **Criterios:** nunca dos workers reclaman el mismo job; leases vencidos se recuperan.
  - **Verificación:** `uv run pytest tests/integration/test_queue.py -q`
  - **Resultado:** Cola transaccional con claim atómico, leases, heartbeats y backoff (test_queue).
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-020** Checkpoints, reanudación tras reinicio y DLQ.
  - **Prioridad:** P0 · **Dependencias:** T-018,T-019 · **Agente:** @builder
  - **Archivos:** `backend/app/pipeline/{worker,stages}.py`
  - **Descripción:** reanudar desde última etapa completada; DLQ tras límite; métricas.
  - **Criterios:** interrupción simulada reanuda sin repetir etapas válidas.
  - **Verificación:** `uv run pytest tests/integration/test_queue.py::test_resume_after_crash -q`
  - **Resultado:** Reanudación tras fallo sin repetir parsing; DLQ tras límite (test_queue).
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-021** Watcher de inbox + importación múltiple + cancelación.
  - **Prioridad:** P1 · **Dependencias:** T-019 · **Agente:** @builder
  - **Archivos:** `backend/app/pipeline/watcher.py`, `app/api/routes/ingestion.py`
  - **Descripción:** watchdog con debounce, escaneo inicial, cancelación cooperativa, reintento.
  - **Criterios:** archivo nuevo en inbox se encola una sola vez; cancelación marca CANCELLED.
  - **Verificación:** `uv run pytest tests/integration/test_watcher.py tests/integration/test_queue.py::test_cancellation -q`
  - **Resultado:** scan_inbox encola y deduplica; watcher con debounce; cancelación cooperativa.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

---

## PHASE 5: IA LOCAL Y RECURSOS

- [x] **T-022** Cliente Ollama async completo (tags/embed/chat/generate/vision).
  - **Prioridad:** P0 · **Dependencias:** T-003 · **Agente:** @builder
  - **Archivos:** `backend/app/llm/ollama.py`, `app/llm/models.py`
  - **Descripción:** detección, listado, timeouts, reintentos/backoff, cancelación, validación Pydantic, métricas.
  - **Criterios:** conexión rechazada se reporta como unavailable sin colgar; respuesta validada.
  - **Verificación:** `uv run pytest tests/unit/test_ollama_client.py -q`
  - **Resultado:** Cliente Ollama: health, tags, embed (nuevo/legacy), chat, JSON y errores.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-023** Resource manager + perfiles ECO/BALANCED/PERFORMANCE/MANUAL.
  - **Prioridad:** P1 · **Dependencias:** T-003 · **Agente:** @builder
  - **Archivos:** `backend/app/resources/manager.py`
  - **Descripción:** RAM/CPU/disco/VRAM detectable, backpressure, límites por perfil.
  - **Criterios:** perfiles aplican batch/jobs/contexto; VRAM no detectable se declara.
  - **Verificación:** `uv run pytest tests/unit/test_resources.py -q`
  - **Resultado:** Perfiles ECO/BALANCED/PERFORMANCE/MANUAL y backpressure por RAM.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-024** Reranker local (Ollama o heurístico) y registro de modelos.
  - **Prioridad:** P1 · **Dependencias:** T-022 · **Agente:** @builder
  - **Archivos:** `backend/app/llm/rerank.py`, `app/db/repositories/settings.py`
  - **Descripción:** rerank opcional con fallback léxico declarado; selección validada de modelos.
  - **Criterios:** modelo inexistente → 422 con alternativas; nunca cambio silencioso.
  - **Verificación:** `uv run pytest tests/unit/test_rerank.py tests/integration/test_settings.py -q`
  - **Resultado:** Reranker heurístico y listwise; cambio de modelo validado (422 sin Ollama).
  - **Estado:** `- [ ]` · **Retries:** `0/3`

---

## PHASE 6: GRAPHRAG Y ANÁLISIS CRUZADO

- [x] **T-025** Extractor de entidades/relaciones/claims (LLM + heurístico).
  - **Prioridad:** P0 · **Dependencias:** T-022,T-017 · **Agente:** @builder
  - **Archivos:** `backend/app/graph/extractor.py`, `app/llm/prompts.py`
  - **Descripción:** JSON validado con Ollama; heurístico real sin LLM; procedencia y confianza.
  - **Criterios:** entidades tipadas, relaciones 7 tipos, claims con excerpt.
  - **Verificación:** `uv run pytest tests/unit/test_graph_extractor.py -q`
  - **Resultado:** Extractor LLM validado + heurístico con entidades, relaciones y claims.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-026** Resolución de entidades con alias y merges auditables.
  - **Prioridad:** P0 · **Dependencias:** T-025 · **Agente:** @builder
  - **Archivos:** `backend/app/graph/resolver.py`, `app/db/repositories/graph.py`
  - **Descripción:** normalización, alias, exacta, similitud, contexto; registro y reversión.
  - **Criterios:** no fusiona ambiguos solo por umbral; merge reversible.
  - **Verificación:** `uv run pytest tests/unit/test_entity_resolution.py -q`
  - **Resultado:** Resolución exacta/alias/fuzzy con tipo compatible; fusión y reversión auditables.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-027** Builder NetworkX, comunidades, centralidad, puentes y API de grafo.
  - **Prioridad:** P0 · **Dependencias:** T-026 · **Agente:** @builder
  - **Archivos:** `backend/app/graph/builder.py`, `app/api/routes/{graph,entities,relations}.py`
  - **Descripción:** reconstrucción desde SQLite, Louvain/greedy, subgrafos, caminos, inspector.
  - **Criterios:** nodos/aristas persistentes; comunidades calculadas; filtros y depth≤2.
  - **Verificación:** `uv run pytest tests/integration/test_graph.py -q`
  - **Resultado:** API de grafo, subgrafo, comunidades, caminos, centralidad y merge/revert.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-028** Cross-linking interdocumental con umbrales y evidencia.
  - **Prioridad:** P1 · **Dependencias:** T-010,T-009 · **Agente:** @builder
  - **Archivos:** `backend/app/pipeline/crosslink.py`
  - **Descripción:** vecinos semánticos excluyendo documento actual, dedup, recalculable.
  - **Criterios:** no enlaza mismo doc; evidencia con similitud; recalcular no duplica.
  - **Verificación:** `uv run pytest tests/integration/test_crosslink.py -q`
  - **Resultado:** Crosslinks entre documentos con umbral y deduplicación por par canónico.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-029** Insights y contradicciones con clasificación y limitaciones.
  - **Prioridad:** P0 · **Dependencias:** T-025,T-028 · **Agente:** @builder
  - **Archivos:** `backend/app/graph/analysis.py`, `app/api/routes/insights.py`
  - **Descripción:** comparación de claims, 6 clases, evidencia A/B, confianza, modelo.
  - **Criterios:** diferencia temática no se marca contradicción; evidencia obligatoria.
  - **Verificación:** `uv run pytest tests/integration/test_insights.py -q`
  - **Resultado:** Análisis cruzado con 6 clases, evidencia A/B y limitaciones (contradicción detectada).
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-030** Resúmenes, glosario, master index y dossier.
  - **Prioridad:** P1 · **Dependencias:** T-022,T-025 · **Agente:** @builder
  - **Archivos:** `backend/app/pipeline/summarize.py`, `app/api/routes/master_index.py`
  - **Descripción:** map-reduce jerárquico o extractivo declarado; temas, puentes, export Markdown.
  - **Criterios:** todo resumen guarda fuentes; índice global actualizado tras READY.
  - **Verificación:** `uv run pytest tests/integration/test_summaries.py -q`
  - **Resultado:** Resúmenes ejecutivos/capítulo, glosario, topics y dossier Markdown.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

---

## PHASE 7: RAG Y REASONING

- [x] **T-031** BM25, búsqueda vectorial y fusión RRF.
  - **Prioridad:** P0 · **Dependencias:** T-008,T-009 · **Agente:** @builder
  - **Archivos:** `backend/app/rag/retrieval.py`
  - **Descripción:** candidatos, filtros de scope, RRF k=60, selección de contexto, rerank opcional.
  - **Criterios:** determinista; métricas de recuperación devueltas.
  - **Verificación:** `uv run pytest tests/unit/test_rrf.py tests/integration/test_rag.py::test_bm25 -q`
  - **Resultado:** BM25, vectorial, RRF y selección de contexto con scope (test_rag).
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-032** Construcción y validación estricta de citas.
  - **Prioridad:** P0 · **Dependencias:** T-031 · **Agente:** @builder
  - **Archivos:** `backend/app/rag/citations.py`
  - **Descripción:** CIT-XXX, excerpt del chunk, verificación de existencia y hash; descarte de falsas.
  - **Criterios:** cita manipulada se elimina y se reporta.
  - **Verificación:** `uv run pytest tests/security/test_citation_tampering.py -q`
  - **Resultado:** Citas CIT-XXX con excerpt literal, documento, páginas y revalidación.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-033** Generación con Ollama + sintetizador extractivo y guardas anti-alucinación.
  - **Prioridad:** P0 · **Dependencias:** T-022,T-032 · **Agente:** @builder
  - **Archivos:** `backend/app/rag/answer.py`, `app/llm/prompts.py`
  - **Descripción:** contexto delimitado, instrucciones de no inventar, cobertura, sin evidencia.
  - **Criterios:** sin Ollama etiqueta fallback; sin evidencia responde ausencia.
  - **Verificación:** `uv run pytest tests/unit/test_answer_guard.py tests/integration/test_ollama_degradation.py -q`
  - **Resultado:** Generación Ollama + extractiva; guard sin evidencia y cobertura declarada.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-034** Servicio de reasoning: HYBRID, GRAPH_SYNTHESIS, CONTRADICTIONS, SCOPED.
  - **Prioridad:** P0 · **Dependencias:** T-031,T-032,T-033 · **Agente:** @builder
  - **Archivos:** `backend/app/rag/service.py`
  - **Descripción:** expansión de grafo 1-2 saltos, scope, ambas perspectivas, persistencia.
  - **Criterios:** cada modo produce citas y evidencia; GraphRAG limitado.
  - **Verificación:** `uv run pytest tests/integration/test_rag.py -q`
  - **Resultado:** Modos HYBRID, GRAPH_SYNTHESIS, CONTRADICTIONS y SCOPED con evidencia.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-035** API de chat, conversaciones, citas y SSE.
  - **Prioridad:** P0 · **Dependencias:** T-034 · **Agente:** @builder
  - **Archivos:** `backend/app/api/routes/{chat,conversations,citations}.py`, `app/api/sse.py`
  - **Descripción:** query sync, stream con eventos estables, historial persistente.
  - **Criterios:** contrato SSE; conversación recuperable; citas por mensaje.
  - **Verificación:** `uv run pytest tests/integration/test_chat_stream.py tests/integration/test_conversations.py -q`
  - **Resultado:** Chat sync, SSE con eventos estables, conversaciones e historial persistente.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-036** API de documentos: lista, ficha, visor, assets, dossier y borrado.
  - **Prioridad:** P0 · **Dependencias:** T-008,T-032 · **Agente:** @builder
  - **Archivos:** `backend/app/api/routes/documents.py`
  - **Descripción:** paginación/filtros, contenido por página, archivo inline, export Markdown, cascada.
  - **Criterios:** 404 uniforme; ruta validada; dossier con citas y evidencia.
  - **Verificación:** `uv run pytest tests/integration/test_documents_api.py -q`
  - **Resultado:** API de documentos: lista, ficha, visor, assets, dossier y borrado.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

---

## PHASE 8: EVALUATION ENGINE

- [x] **T-037** Métricas de recuperación y calidad de citas.
  - **Prioridad:** P0 · **Dependencias:** T-031 · **Agente:** @builder
  - **Archivos:** `backend/app/evaluation/metrics.py`
  - **Descripción:** Recall@K, Precision@K, MRR, nDCG, citation accuracy/coverage.
  - **Criterios:** valores verificables por fórmula con casos conocidos.
  - **Verificación:** `uv run pytest tests/unit/test_metrics.py -q`
  - **Resultado:** Recall@K, Precision@K, MRR, nDCG y citation accuracy verificados por fórmula.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-038** Runner de benchmarks, datasets e informes comparables.
  - **Prioridad:** P0 · **Dependencias:** T-037,T-034 · **Agente:** @builder
  - **Archivos:** `backend/app/evaluation/runner.py`, `app/api/routes/evaluation.py`
  - **Descripción:** datasets sintéticos/importados, ejecución repetible, persistencia y comparación.
  - **Criterios:** dos ejecuciones comparables; resultados persistidos.
  - **Verificación:** `uv run pytest tests/integration/test_evaluation.py -q`
  - **Resultado:** Benchmarks con dataset sintético, persistencia y comparación entre ejecuciones.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

---

## PHASE 9: FRONTEND

- [x] **T-039** Scaffold Vite+TS+Tailwind, design tokens y primitivas UI.
  - **Prioridad:** P0 · **Dependencias:** T-002 · **Agente:** @builder → @ui-artisan
  - **Archivos:** `frontend/{package.json,vite.config.ts,tailwind.config.js,src/styles/*,src/components/ui/*}`
  - **Descripción:** tokens, layout, Skeleton/EmptyState/ErrorBanner, tipografía, foco visible.
  - **Criterios:** typecheck/lint/build OK; AA y responsive base.
  - **Verificación:** `cd frontend && npm run typecheck && npm run lint && npm run build`
  - **Resultado:** Vite+TS+Tailwind, tokens, primitivas UI y estados; typecheck/lint/build OK.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-040** Dashboard conectado a métricas reales.
  - **Prioridad:** P0 · **Dependencias:** T-039,T-006 · **Agente:** @builder → @ui-artisan
  - **Archivos:** `frontend/src/features/dashboard/*`, `src/pages/DashboardPage.tsx`
  - **Descripción:** documentos, jobs, entidades, comunidades, consultas, motores, recursos, actividad.
  - **Criterios:** sin datos hardcodeados; loading/empty/error; responsive.
  - **Verificación:** `npx vitest run src/features/dashboard`
  - **Resultado:** Dashboard conectado a /system/dashboard; test Vitest con métricas reales mockeadas.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-041** Ingestion Center: drag&drop, cola, progreso por etapas, logs, cancelar/reintentar.
  - **Prioridad:** P0 · **Dependencias:** T-039,T-021 · **Agente:** @builder → @ui-artisan
  - **Archivos:** `frontend/src/features/ingestion/*`, `src/pages/IngestionPage.tsx`
  - **Descripción:** upload múltiple real, refresco de estado, errores y acciones.
  - **Criterios:** conectado a API; estados completos.
  - **Verificación:** `npx vitest run src/features/ingestion`
  - **Resultado:** Ingesta drag&drop, cola, 9 etapas, cancelar/reintentar/reprocesar y scan inbox.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-042** Knowledge Chat: streaming, modos, scope, markdown, citas clicables, panel de fuentes.
  - **Prioridad:** P0 · **Dependencias:** T-039,T-035 · **Agente:** @builder → @ui-artisan
  - **Archivos:** `frontend/src/features/chat/*`, `src/pages/ChatPage.tsx`
  - **Descripción:** SSE real, historial, tablas/fórmulas, comparación de evidencias.
  - **Criterios:** streaming y citas operativas; sanitización.
  - **Verificación:** `npx vitest run src/features/chat`
  - **Resultado:** Chat con SSE real, modos, scope, Markdown, citas clicables y panel de fuentes.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-043** Library + ficha documental + visor + exportación.
  - **Prioridad:** P0 · **Dependencias:** T-039,T-036 · **Agente:** @builder → @ui-artisan
  - **Archivos:** `frontend/src/features/library/*`, `src/pages/{LibraryPage,DocumentPage}.tsx`
  - **Descripción:** grid, filtros, ficha, visor por página, resumen, entidades, conexiones, dossier.
  - **Criterios:** abre cita en página; descarga Markdown; estados completos.
  - **Verificación:** `npx vitest run src/features/library`
  - **Resultado:** Biblioteca con filtros, ficha, visor PDF/texto, entidades, conexiones y dossier.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-044** Knowledge Graph con Cytoscape, filtros, comunidades e inspector.
  - **Prioridad:** P0 · **Dependencias:** T-039,T-027 · **Agente:** @builder → @ui-artisan
  - **Archivos:** `frontend/src/features/graph/*`, `src/pages/GraphPage.tsx`
  - **Descripción:** zoom/pan/búsqueda, tipos, subgrafo, panel de evidencia y navegación.
  - **Criterios:** datos reales; rendimiento aceptable; responsive.
  - **Verificación:** `npx vitest run src/features/graph`
  - **Resultado:** Grafo Cytoscape con filtros, comunidades, inspector, subgrafo y caminos.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-045** Master Index explorable por temática.
  - **Prioridad:** P1 · **Dependencias:** T-039,T-030 · **Agente:** @builder → @ui-artisan
  - **Archivos:** `frontend/src/features/master-index/*`, `src/pages/MasterIndexPage.tsx`
  - **Descripción:** árbol de temas, autores, puentes, contradicciones, documentos.
  - **Criterios:** navegación y filtros reales; estados completos.
  - **Verificación:** `npx vitest run src/features/master-index`
  - **Resultado:** Índice maestro por temas, puentes, contradicciones y autores.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-046** System Control: salud, modelos, recursos, logs, mantenimiento y evaluación.
  - **Prioridad:** P0 · **Dependencias:** T-039,T-023 · **Agente:** @builder → @ui-artisan
  - **Archivos:** `frontend/src/features/settings/*`, `src/pages/SystemPage.tsx`, `EvaluationPage.tsx`
  - **Descripción:** health, cambio validado de modelos, perfiles, reindex, backup, diagnósticos, benchmarks.
  - **Criterios:** acciones conectadas; validación y confirmaciones; estados completos.
  - **Verificación:** `npx vitest run src/features/settings`
  - **Resultado:** Control: health, modelos, recursos, integridad, mantenimiento, backups y logs.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-047** Tests frontend (Vitest) y E2E Playwright.
  - **Prioridad:** P0 · **Dependencias:** T-040..T-046 · **Agente:** @qa-verifier
  - **Archivos:** `frontend/src/**/__tests__/*`, `frontend/e2e/*`
  - **Descripción:** estados, sanitización, dashboard, y flujo E2E contra backend real.
  - **Criterios:** vitest verde; Playwright smoke verde.
  - **Verificación:** `npm run typecheck && npm run lint && npm run build && npx vitest run && npx playwright test`
  - **Resultado:** Vitest 13 tests + Playwright E2E completo verdes.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

---

## PHASE 10: SEGURIDAD Y HARDENING

- [x] **T-048** Defensa prompt injection + sanitización de contexto/salida.
  - **Prioridad:** P0 · **Dependencias:** T-033 · **Agente:** @builder → @redteam-auditor
  - **Archivos:** `backend/app/llm/prompts.py`, `backend/app/rag/answer.py`
  - **Descripción:** delimitadores, instrucciones inmutables, sin herramientas, truncado, guardas.
  - **Criterios:** documento malicioso no cambia acciones ni política.
  - **Verificación:** `uv run pytest tests/security/test_prompt_injection.py -q`
  - **Resultado:** SYSTEM_PROMPT endurecido + contexto delimitado + guardas anti-inyección.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-049** Suite de seguridad backend completa (traversal, zip/XML, SSRF, citas, rate limit, logs).
  - **Prioridad:** P0 · **Dependencias:** T-048 · **Agente:** @qa-verifier
  - **Archivos:** `backend/tests/security/*`
  - **Descripción:** pruebas adversariales con evidencia real.
  - **Criterios:** todas pasan; sin skips injustificados.
  - **Verificación:** `uv run pytest tests/security -q`
  - **Resultado:** Suite security backend completa: 18 pruebas adversariales PASS.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-050** Auditoría AppSec completa y remediación.
  - **Prioridad:** P0 · **Dependencias:** T-049,T-047 · **Agente:** @redteam-auditor
  - **Archivos:** `.factory/SECURITY_AUDIT.md`, código afectado
  - **Descripción:** OWASP Top 10 + LLM Top 10, dependencias, secretos, headers, permisos.
  - **Criterios:** 0 CRITICAL / 0 HIGH; hallazgos MEDIUM documentados o corregidos.
  - **Verificación:** `grep -E "CRITICAL|HIGH" .factory/SECURITY_AUDIT.md` y `make audit`
  - **Resultado:** pip-audit 0; npm audit 0 high/critical; 4 low aceptadas; veredicto APPROVED.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

---

## PHASE 11: BACKUP, OPERACIONES Y DOCUMENTACIÓN

- [x] **T-051** Servicio de backup/restore consistente y verificado.
  - **Prioridad:** P0 · **Dependencias:** T-008,T-009 · **Agente:** @builder
  - **Archivos:** `backend/app/backup/service.py`, `app/api/routes/maintenance.py`
  - **Descripción:** SQLite Backup API, snapshot Qdrant/assets, manifiesto SHA-256, restore aislado.
  - **Criterios:** backup verificable; restore en directorio nuevo reproduce datos.
  - **Verificación:** `uv run pytest tests/integration/test_backup.py -q`
  - **Resultado:** Backup consistente, manifiesto SHA-256, verificación y restore aislado verificado.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-052** Scripts operativos: doctor, backup, restore, update, uninstall.
  - **Prioridad:** P0 · **Dependencias:** T-051,T-007 · **Agente:** @builder
  - **Archivos:** `scripts/{doctor,backup,restore,update,uninstall}.sh`
  - **Descripción:** diagnóstico JSON, backups fechados, restore aislado, actualización segura.
  - **Criterios:** códigos de salida correctos; sin tocar datos activos en restore.
  - **Verificación:** `bash scripts/doctor.sh --json`
  - **Resultado:** doctor/backup/restore/update/uninstall + start/stop/status implementados y probados.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-053** Documentación: README, instalación, API, seguridad, usuario, operaciones, troubleshooting.
  - **Prioridad:** P1 · **Dependencias:** T-046 · **Agente:** @builder
  - **Archivos:** `README.md`, `docs/*.md`
  - **Descripción:** comandos exactos, env vars, flujos, limitaciones y activación de Ollama.
  - **Criterios:** reproducible desde entorno limpio; sin datos inventados.
  - **Verificación:** `test -f README.md && ls docs`
  - **Resultado:** README profesional + 7 guías en docs/ + capturas reales.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

---

## PHASE 12: VALIDACIÓN FINAL

- [x] **T-054** Suite completa backend + cobertura + lint + mypy.
  - **Prioridad:** P0 · **Dependencias:** T-049 · **Agente:** @qa-verifier
  - **Archivos:** `backend/tests/**`, `pyproject.toml`
  - **Descripción:** ejecutar todo, corregir fallos, medir cobertura real.
  - **Criterios:** 0 fallos; lint/mypy limpios; cobertura ≥65%.
  - **Verificación:** `cd backend && uv run ruff check . && uv run mypy app && uv run pytest -q --cov=app`
  - **Resultado:** 182 tests PASS; ruff/mypy limpios; cobertura 82%.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-055** E2E de los 6 formatos, RAG con citas, grafo, backup/restore y VLM off.
  - **Prioridad:** P0 · **Dependencias:** T-054 · **Agente:** @qa-verifier
  - **Archivos:** `backend/tests/e2e/*`
  - **Descripción:** validación funcional integral contra almacenamiento temporal real.
  - **Criterios:** todos los flujos obligatorios pasan.
  - **Verificación:** `cd backend && uv run pytest tests/e2e -q`
  - **Resultado:** E2E de 6 formatos, OCR, RAG con citas, grafo y backup/restore PASS.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-056** Pruebas de rendimiento y memoria con umbrales.
  - **Prioridad:** P1 · **Dependencias:** T-054 · **Agente:** @qa-verifier
  - **Archivos:** `backend/tests/performance/*`
  - **Descripción:** medir ingesta, BM25, vector, RRF, health, memoria.
  - **Criterios:** dentro de límites duros; resultados anexados.
  - **Verificación:** `cd backend && uv run pytest tests/performance -q -m perf`
  - **Resultado:** Perf: ingest 0.42 s; BM25 p95 1.5 ms; RAG p95 15 ms; memoria bajo umbral.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-057** Arranque limpio end-to-end (backend+frontend) y verificación de API real.
  - **Prioridad:** P0 · **Dependencias:** T-055,T-047 · **Agente:** @qa-verifier
  - **Archivos:** `scripts/start.sh`, logs
  - **Descripción:** arrancar, comprobar health, subir fixture, consultar, apagar.
  - **Criterios:** flujo completo sin errores en logs.
  - **Verificación:** `./scripts/start.sh && curl -sf http://127.0.0.1:8000/api/v1/system/health && ./scripts/stop.sh`
  - **Resultado:** start/status/stop con frontend compilado, health, OpenAPI y raíz HTML verificados.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-058** Actualización de contratos, auditoría final y Definition of Done.
  - **Prioridad:** P0 · **Dependencias:** T-050,T-057 · **Agente:** @architect
  - **Archivos:** `.factory/*`, `SPEC.md` ACs
  - **Descripción:** marcar ACs con evidencia; actualizar riesgos, auditoría y decisiones.
  - **Criterios:** cada AC con test/comando real; sin afirmaciones sin evidencia.
  - **Verificación:** revisión cruzada AC ↔ test ejecutado
  - **Resultado:** AC-01..AC-43 marcados con evidencia; contratos y auditoría actualizados.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-059** Informe final de la Software Factory.
  - **Prioridad:** P0 · **Dependencias:** T-058 · **Agente:** @architect
  - **Archivos:** `.factory/FINAL_REPORT.md`
  - **Descripción:** 16 secciones exigidas con comandos y resultados reales, limitaciones y operación.
  - **Criterios:** sin métricas inventadas; limitaciones explícitas.
  - **Verificación:** `test -f .factory/FINAL_REPORT.md && wc -l .factory/FINAL_REPORT.md`
  - **Resultado:** `.factory/FINAL_REPORT.md` con 18 secciones, comandos reales, cobertura 82%, auditoría 0 high/critical y limitaciones declaradas.
  - **Estado:** `- [ ]` · **Retries:** `0/3`

- [x] **T-060** README profesional y publicación en GitHub.
  - **Prioridad:** P0 · **Dependencias:** T-059 · **Agente:** @architect
  - **Archivos:** `README.md`, `.git/config`
  - **Descripción:** README exhaustivo (instalación, arquitectura, motores, uso, API, seguridad, operación, limitaciones) y push a `https://github.com/murdok1982/AUTORAG-FORGE-2.0`.
  - **Criterios:** README completo y veraz; remoto configurado; push confirmado o bloqueo externo documentado con evidencia.
  - **Verificación:** `git remote -v && git push -u origin main` (o `gh repo create`)
  - **Resultado:** README profesional verificado; remoto configurado; push a origin/main realizado correctamente (rama nueva).
  - **Estado:** `- [ ]` · **Retries:** `0/3`

---

## DYNAMIC SECURITY & QA REMEDIATION QUEUE

> `@redteam-auditor` o `@qa-verifier` añaden aquí tareas `SEC-FIX-XXX` si detectan fallos antes del Exit Gate.

*(Vacío inicialmente)*

---

## CIRCUIT BREAKER & FAILURE ESCALATION LOG

| Task ID | Attempt | Failure Symptom / Stack Trace Summary | Root Cause & Architectural Fix (`@architect`) |
| :--- | :--- | :--- | :--- |
| — | — | — | — |

---

## PHASE 13: HARDENING P0/P1 — SPEC-001..SPEC-009 (2026-11-27)

- [x] **T-061** Aislamiento de scope en todos los motores de recuperación.
  - **Prioridad:** P0 · **Dependencias:** T-043 · **Agente:** @builder
  - **Archivos:** `backend/app/rag/retrieval.py`, `backend/app/rag/service.py`, `backend/app/db/repositories/chunks.py`
  - **Descripción:** Corregir fallback LIKE y BM25, doble barrera en memoria, vecinos y evidencia de grafo filtrados.
  - **Criterios:** dos corpus; consulta restringida nunca devuelve documentos externos con BM25/Qdrant caídos.
  - **Verificación:** `cd backend && uv run pytest tests/security/test_scope_isolation.py -q`
  - **Resultado:** 5 pruebas adversariales PASS; retrieval 90% cobertura.
  - **Estado:** `- [x]` · **Retries:** `0/3`

- [x] **T-062** SSRF estricto en configuración y cliente Ollama.
  - **Prioridad:** P0 · **Dependencias:** T-003 · **Agente:** @builder
  - **Archivos:** `backend/app/core/net.py`, `app/config.py`, `app/llm/ollama.py`
  - **Descripción:** Parsing de URL + `ipaddress`, rechazo de userinfo/query/fragment/backslash/puertos inválidos; bind público con ACK explícito.
  - **Criterios:** `127.0.0.1.evil.com`, `localhost.evil.com`, IP decimal/octal y esquemas no http rechazados.
  - **Verificación:** `cd backend && uv run pytest tests/unit/test_net.py tests/security/test_ssrf.py -q`
  - **Resultado:** matriz de 20+ vectores PASS; `net.py` 89%.
  - **Estado:** `- [x]` · **Retries:** `0/3`

- [x] **T-063** Rate limiter con memoria acotada y métricas.
  - **Prioridad:** P0 · **Dependencias:** T-006 · **Agente:** @builder
  - **Archivos:** `backend/app/security/rate_limit.py`, `app/api/routes/system.py`
  - **Descripción:** `max_keys`, barrido periódico, expulsión controlada, métricas y endpoint de postura.
  - **Criterios:** 500 claves → ≤10 buckets; rechazos y expulsiones observables.
  - **Verificación:** `cd backend && uv run pytest tests/unit/test_rate_limit.py -q`
  - **Resultado:** 4 pruebas PASS; cobertura 98%.
  - **Estado:** `- [x]` · **Retries:** `0/3`

- [x] **T-064** Sesión administrativa con cookie HttpOnly, CSRF y revocación.
  - **Prioridad:** P0 · **Dependencias:** T-063 · **Agente:** @builder
  - **Archivos:** `backend/app/db/migrations/003_admin_sessions.sql`, `app/db/repositories/sessions.py`, `app/api/routes/session.py`, `app/api/deps.py`, `app/main.py`
  - **Descripción:** Login/logout/rotate/revoke, hashes en BD, double-submit CSRF, validación de Origin, expiración.
  - **Criterios:** sin token en localStorage; mutaciones con cookie exigen CSRF; cross-site 403.
  - **Verificación:** `cd backend && uv run pytest tests/security/test_sessions.py tests/unit/test_sessions_repo.py -q`
  - **Resultado:** 14 pruebas PASS; sesiones 97%; `X-API-Token` preservado para CLI.
  - **Estado:** `- [x]` · **Retries:** `0/3`

- [x] **T-065** Sandbox de parsers en subproceso con límites de recursos.
  - **Prioridad:** P0 · **Dependencias:** T-018 · **Agente:** @builder
  - **Archivos:** `backend/app/ingestion/sandbox.py`, `parser_worker.py`, `pipeline/runner.py`, `parsers/pdf.py`
  - **Descripción:** Subproceso + `RLIMIT_AS/CPU/NOFILE/FSIZE`, timeout con killpg, temp privado y limpieza; límite de páginas PDF.
  - **Criterios:** TXT parseado aislado; timeout real; sin residuos en `storage/tmp`.
  - **Verificación:** `cd backend && uv run pytest tests/security/test_parser_sandbox.py -q`
  - **Resultado:** 3 pruebas PASS; OCR real validado con límite 3072 MB; suite completa con sandbox en E2E Markdown.
  - **Estado:** `- [x]` · **Retries:** `0/3`

- [x] **T-066** RAG 2.0: Weighted RRF, vecinos parent-child y rerank blindado.
  - **Prioridad:** P1 · **Dependencias:** T-061 · **Agente:** @builder
  - **Archivos:** `app/rag/retrieval.py`, `app/config.py`
  - **Descripción:** Pesos configurables, expansión determinista con presupuesto y scope, rerank que solo reordena.
  - **Criterios:** orden determinista; peso 0 desactiva fuente; vecinos externos descartados.
  - **Verificación:** `cd backend && uv run pytest tests/unit/test_retrieval_fusion.py tests/security/test_scope_isolation.py -q`
  - **Resultado:** 9 pruebas PASS.
  - **Estado:** `- [x]` · **Retries:** `0/3`

- [x] **T-067** Citation Evidence Engine con hash de fragmento.
  - **Prioridad:** P1 · **Dependencias:** T-066 · **Agente:** @builder
  - **Archivos:** `app/contracts.py`, `app/rag/citations.py`, `tests/unit/test_citations.py`
  - **Descripción:** `chunk_hash` en citas, verificación SHA-256 del contenido y del hash persistido.
  - **Criterios:** contenido alterado o hash cambiado → cita inválida.
  - **Verificación:** `cd backend && uv run pytest tests/unit/test_citations.py tests/security/test_citation_tampering.py -q`
  - **Resultado:** pruebas PASS; citas 82%.
  - **Estado:** `- [x]` · **Retries:** `0/3`

- [x] **T-068** Evaluation 2.0 con métricas de contexto/generación/citas.
  - **Prioridad:** P1 · **Dependencias:** T-067 · **Agente:** @builder
  - **Archivos:** `app/evaluation/metrics.py`, `app/evaluation/runner.py`
  - **Descripción:** Context precision/recall/relevance; answer relevancy, groundedness, faithfulness; citation precision/recall/coverage deterministas.
  - **Criterios:** fórmulas verificadas por test; sin juez LLM simulado.
  - **Verificación:** `cd backend && uv run pytest tests/unit/test_metrics.py tests/integration/test_evaluation.py -q`
  - **Resultado:** 16 casos métricos + integración PASS.
  - **Estado:** `- [x]` · **Retries:** `0/3`

- [x] **T-069** Observabilidad con histórico local y export sin secretos.
  - **Prioridad:** P2 · **Dependencias:** T-063 · **Agente:** @builder
  - **Archivos:** `app/db/migrations/004_metric_samples.sql`, `app/observability/history.py`, `app/api/routes/system.py`
  - **Descripción:** `metric_samples` con retención 5000, `/system/history`, dashboard registra muestras, export incluye historia y seguridad.
  - **Criterios:** muestra cada ≤30 s; sin tokens/contenido; retención.
  - **Verificación:** `cd backend && uv run pytest tests/integration/test_insights.py -q`
  - **Resultado:** PASS.
  - **Estado:** `- [x]` · **Retries:** `0/3`

- [x] **T-070** Frontend de sesión y postura de seguridad + verificación integral.
  - **Prioridad:** P1 · **Dependencias:** T-064,T-069 · **Agente:** @builder + @ui-artisan
  - **Archivos:** `frontend/src/api/client.ts`, `api/types.ts`, `hooks/useApi.ts`, `features/system/SystemPage.tsx`, `api/__tests__/client.test.ts`
  - **Descripción:** Login/logout con cookie, CSRF en mutaciones, panel de seguridad con loading/error, sin localStorage.
  - **Criterios:** typecheck, ESLint, Vitest, build y Playwright verdes.
  - **Verificación:** `bash scripts/frontend.sh typecheck && bash scripts/frontend.sh lint && bash scripts/frontend.sh test && bash scripts/frontend.sh build && bash scripts/frontend.sh e2e`
  - **Resultado:** 16 Vitest PASS; build 4.1 s; Playwright 1/1 PASS.
  - **Estado:** `- [x]` · **Retries:** `0/3`

### Backlog PENDIENTE (no simulado)

- [ ] **T-071** Query rewriting/expansion con LLM local (requiere modelo y métricas de latencia).
- [ ] **T-072** Sharding léxico o motor BM25 externo para >250k chunks (límite medido).
- [ ] **T-073** Aislamiento de red por namespace para parsers (requiere privilegios; no Docker).
- [ ] **T-074** Benchmark 1M chunks y concurrencia multi-worker.
- [ ] **T-075** Actualización de KaTeX a 0.19.x (4 advisories LOW; cambio breaking).

---

## PHASE V3: EVOLUCIÓN 3.0 (2026-12-02)

> Los estados se calculan a partir de evidencia ejecutada. Una tarea solo pasa a
> `[x]` cuando el código está conectado, las pruebas existen y se han ejecutado.

- [x] **V3-001** Auditoría de baseline y registro de estado real.
  - **Agente:** @chief-architect + @qa-verifier
  - **Archivos:** `.factory/AUDIT_V3.md`, `BASELINE.md`, `RISK_REGISTER.md`,
    `TECHNICAL_DEBT.md`, `COMPATIBILITY_MATRIX.md`
  - **Evidencia:** suite 269 PASS baseline; cifras de cobertura; 28/43 refs SPEC
    no resolubles; hallazgos A-01…A-07.
  - **Estado:** `- [x]` · **Retries:** `0/3`

- [x] **V3-002** Integridad de citas: rechazo de CIT inexistentes y paridad SSE.
  - **Agente:** @evidence-engineer + @security-redteam
  - **Archivos:** `backend/app/rag/citations.py`, `rag/service.py`,
    `api/routes/chat.py`, `tests/unit/test_citations.py`,
    `tests/integration/test_citation_parity.py`
  - **Criterios:** ningún `CIT-*` no verificado sobrevive; normal y SSE
    seleccionan las mismas citas; `/citations/validate` usa la validación
    canónica.
  - **Verificación:** `uv run pytest tests/unit/test_citations.py
    tests/security/test_citation_tampering.py
    tests/integration/test_citation_parity.py -q`
  - **Resultado:** PASS; commit `ce9c544`.
  - **Estado:** `- [x]` · **Retries:** `0/3`

- [x] **V3-003** Motor de afirmaciones y verificación en tres niveles.
  - **Agente:** @evidence-engineer
  - **Archivos:** `backend/app/rag/claims.py`, `contracts.py`, `rag/service.py`,
    `tests/unit/test_claims.py`
  - **Criterios:** claims atómicos tipados; sin evidencia →
    `INSUFFICIENT_EVIDENCE`; nivel 3 declarado como `lexical_overlap`; claims
    persistidos y presentes en SSE.
  - **Verificación:** `uv run pytest tests/unit/test_claims.py
    tests/integration/test_citation_parity.py -q`
  - **Resultado:** 10 pruebas unitarias + paridad PASS; commit `f7aa5bb`.
  - **Estado:** `- [x]` · **Retries:** `0/3`

- [x] **V3-004** Normalización SDD: referencias de verificación y pruebas faltantes.
  - **Agente:** @qa-verifier
  - **Archivos:** `.factory/SPEC.md`, `backend/tests/integration/test_conversations.py`,
    `test_ollama_degradation.py`, `test_graph.py`, `test_indexing.py`,
    `frontend/src/lib/__tests__/sanitize.test.ts`
  - **Criterios:** las 43 referencias resuelven a archivo/función existente; se
    añaden pruebas de conversaciones, degradación Ollama, procedencia de grafo,
    reindexación idempotente y saneado XSS.
  - **Verificación:** `uv run pytest -q` (298 PASS) + `bash scripts/frontend.sh
    typecheck && lint && test` (20 PASS).
  - **Resultado:** 0 referencias no resolubles; commit `V3-004`.
  - **Estado:** `- [x]` · **Retries:** `0/3`

- [x] **V3-005** Query Planner adaptativo con justificación y métricas.
  - **Agente:** @rag-engineer
  - **Archivos:** `backend/app/rag/planner.py`, `rag/retrieval.py`, `rag/service.py`,
    `tests/unit/test_planner.py`, `tests/integration/test_planner_api.py`
  - **Criterios:** intención y complejidad deterministas; plan expuesto en query y
    SSE; etapas opcionales desactivadas en consultas simples; grafo solicitado
    por intención relacional; sin cambios de pesos no medidos.
  - **Verificación:** `uv run pytest tests/unit/test_planner.py
    tests/integration/test_planner_api.py -q` (12 PASS) + suite 310 PASS.
  - **Estado:** `- [x]` · **Retries:** `0/3`
- [x] **V3-006** Chunking adaptativo por formato/estructura con experimentos.
  - **Archivos:** `pipeline/chunking_policy.py`, `pipeline/runner.py`,
    `tests/unit/test_chunking_policy.py`
  - **Resultado:** 6 perfiles deterministas, versión adaptativa persistida, 8 PASS.
- [x] **V3-007** Grafo temporal: intervalos de validez e historial (contradicciones temporales pendientes).
  - **Archivos:** `db/migrations/008_temporal_graph.sql`, `db/repositories/graph.py`,
    `api/routes/graph.py`, `tests/integration/test_graph.py`
  - **Criterios:** `valid_from/valid_to` en relaciones y claims; filtro `as_of` en
    grafo y relaciones; historial de entidad; intervalos inválidos rechazados.
  - **Resultado:** 4 pruebas nuevas; pendiente detección semántica de contradicciones temporales.
- [x] **V3-008** Orquestador multiagente con supervisor, presupuesto y límites.
  - **Archivos:** `rag/agents.py`, `rag/service.py`, `tests/unit/test_agents.py`
  - **Resultado:** 6 agentes, presupuesto de pasos, bloqueo por scope, traza en API/SSE;
    9 pruebas + paridad.
- [x] **V3-009** Parsers HTML/CSV/XLSX/PPTX/JSON/XML en el registro extensible.
  - **Agente:** @multimodal-engineer + @backend-engineer
  - **Archivos:** `backend/app/ingestion/parsers/structured.py`, `registry.py`,
    `core/security.py`, `api/routes/ingestion.py`, `api/routes/documents.py`,
    `tests/unit/test_structured_parsers.py`, `tests/integration/test_structured_ingestion.py`
  - **Criterios:** detección por contenido (no extensión), rechazo de ZIP
    disfrazado y XML con entidades, límites de filas/columnas/tamaño, ingesta
    end-to-end con chunks.
  - **Verificación:** 11 pruebas unitarias + 5 de integración; suite 326 PASS.
  - **Estado:** `- [x]` · **Retries:** `0/3`
- [~] **V3-010** Evaluation Lab ampliado con benchmarks reproducibles y regresiones.
  - **Progreso:** métricas claim_support/partial/unsupported y persistencia de claims
    por resultado (migración 007). Pendiente: informe automático de regresiones.
- [x] **V3-011** Memoria de conocimiento con procedencia, caducidad y auditoría.
  - **Agente:** @evidence-engineer + @backend-engineer
  - **Archivos:** `db/migrations/006_knowledge_memory.sql`,
    `db/repositories/memory.py`, `api/routes/memory.py`, `rag/service.py`,
    `tests/integration/test_memory.py`
  - **Criterios:** procedencia obligatoria; TTL; búsqueda solo de entradas
    activas; olvido auditado; la memoria no se inyecta en el prompt ni se
    presenta como evidencia; cada consulta RAG se registra con sus citas.
  - **Verificación:** 10 pruebas PASS; suite 345 PASS.
  - **Estado:** `- [x]` · **Retries:** `0/3`
- [ ] **V3-012** Resource Intelligence: backpressure medido y benchmarks 250k/500k.
- [x] **V3-013** Model & Index Registry unificado con rollback.
  - **Agente:** @chief-architect + @backend-engineer
  - **Archivos:** `db/migrations/005_artifact_registry.sql`,
    `db/repositories/registry.py`, `api/routes/registry.py`, `core/container.py`,
    `tests/integration/test_registry.py`
  - **Criterios:** identidad inmutable por checksum; activación por tipo con
    historial; rollback re-activando la versión previa; embeddings de dimensión
    distinta marcan `requires_reindex`; seed idempotente de parsers, chunking,
    modelos, índice y datasets.
  - **Verificación:** 9 pruebas PASS; suite 335 PASS.
  - **Estado:** `- [x]` · **Retries:** `0/3`
- [~] **V3-014** Intelligence Workspace: Evidence Explorer, Agent Monitor, Benchmarks.
  - **Progreso:** Evidence Explorer, plan de recuperación y Agent Monitor integrados
    en Chat con datos reales; pendientes Benchmark Comparison y Registry UI.
  - **Verificación parcial:** `bash scripts/frontend.sh typecheck && lint && test`
    (24 Vitest PASS).
- [~] **V3-015** Security hardening: cifrado en reposo, SBOM y supply chain.
  - **Progreso:** SBOM CycloneDX 1.5 local (`app/security/sbom.py`, `scripts/sbom.sh`,
    6 pruebas). Pendiente: cifrado en reposo.
- [x] **V3-016** SDK Python tipado para integraciones locales.
  - **Archivos:** `app/sdk/client.py`, `tests/unit/test_sdk.py`
  - **Resultado:** cliente loopback con query/SSE/upload/registry/memory; 6 PASS.
- [ ] **V3-017** Cobertura global 90 % con módulos críticos ≥ 95 %.

### Evidencia V3 ejecutada

| Fecha | Tarea | Comando | Resultado |
|---|---|---|---|
| 2026-12-02 | V3-002 | `pytest tests/unit/test_citations.py tests/integration/test_citation_parity.py` | PASS |
| 2026-12-02 | V3-003 | `pytest tests/unit/test_claims.py` | 10 PASS |
| 2026-12-02 | Suite completa | `uv run pytest -q` | 287 PASS |
| 2026-12-02 | Lint/tipos | `ruff check . && mypy app` | limpio |

---

## PHASE V4: CORRECCIÓN P0/P1 Y GOBERNANZA (2026-12-04)

> Estados basados en ejecución real de esta auditoría. La cabecera histórica
> `82/92` no se reutiliza como evidencia: contiene casillas antiguas con
> `Estado: - [ ]`. Ver `BASELINE_AUDIT.md` y `TRACEABILITY_MATRIX.md`.

- [x] **V4-001** Verificación canónica de citas y contrato de rechazo.
  - **Prioridad:** P0 · **Agente:** @evidence-engineer
  - **Archivos:** `app/contracts.py`, `app/rag/citations.py`, `app/api/routes/chat.py`
  - **Criterios:** fuente, integridad SHA-256, extracto, páginas, sección y
    scope verificados por separado; hash ausente/malformado rechazado en
    producción; motivo y timestamp persistidos.
  - **Evidencia:** `tests/unit/test_citation_verification.py` (19),
    `tests/integration/test_citation_provenance.py` (4); `ruff`/`mypy` limpios.

- [x] **V4-002** Claims con estados canónicos y segunda evaluación.
  - **Prioridad:** P1 · **Agente:** @evidence-engineer
  - **Archivos:** `app/rag/claims.py`, `app/rag/agents.py`, `app/config.py`
  - **Criterios:** `SUPPORTED`, `PARTIALLY_SUPPORTED`, `CONTRADICTED`,
    `INSUFFICIENT_EVIDENCE`, `UNVERIFIED`; decisión registrada; umbral
    configurable; el generador no es la única autoridad.
  - **Evidencia:** `tests/unit/test_claims.py` (11),
    `tests/unit/test_claim_support.py` (5); el supervisor bloquea
    contradicciones.

- [x] **V4-003** Procedencia persistida de citas.
  - **Prioridad:** P0 · **Agente:** @database-engineer
  - **Archivos:** `app/db/migrations/009_citation_integrity.sql`,
    `app/db/repositories/chat.py`
  - **Criterios:** `chunk_hash`, `doc_sha256`, `doc_version`, `source` y
    `verification_json` sobreviven al reinicio y se revalidan.

- [x] **V4-004** Reindexación atómica con generaciones y rollback.
  - **Prioridad:** P0 · **Agente:** @database-engineer
  - **Archivos:** `app/db/migrations/011_chunk_generations.sql`,
    `app/db/repositories/chunks.py`, `app/pipeline/runner.py`
  - **Criterios:** swap transaccional, historial, rollback y poda; la generación
    activa permanece consultable hasta el commit.
  - **Evidencia:** `tests/unit/test_chunk_generations.py` (3),
    `tests/integration/test_reindex_generations.py` (1).

- [x] **V4-005** Outbox transaccional recuperable.
  - **Prioridad:** P0 · **Agente:** @database-engineer
  - **Archivos:** `app/db/migrations/010_outbox_resilience.sql`,
    `app/db/repositories/indexing.py`, `app/pipeline/indexing.py`
  - **Criterios:** idempotencia, lease, claim atómico, backoff con jitter, DLQ,
    recuperación de leases y orden por documento/generación.
  - **Evidencia:** `tests/unit/test_outbox_resilience.py` (6).

- [x] **V4-006** Validación estricta de embeddings.
  - **Prioridad:** P1 · **Agente:** @local-ai-engineer
  - **Archivos:** `app/vector/validation.py`, `app/vector/embeddings.py`,
    `app/vector/store.py`, `app/pipeline/indexing.py`
  - **Criterios:** cardinalidad, dimensión, tipo, NaN/infinito, norma; un lote
    inválido no borra ni escribe el índice; digest del índice en payload.
  - **Evidencia:** `tests/unit/test_embedding_validation.py` (8),
    `tests/unit/test_embedding_batch_atomicity.py` (2).

- [x] **V4-007** Guardia de sandbox en producción.
  - **Prioridad:** P0 · **Agente:** @security-engineer
  - **Archivos:** `app/config.py`, `app/pipeline/runner.py`
  - **Criterios:** desactivar el sandbox exige `AUTORAG_ALLOW_UNSAFE_PARSER=true`.
  - **Evidencia:** `tests/unit/test_config.py::test_disabling_parser_sandbox_requires_explicit_ack`.

- [x] **V4-008** Artefactos de auditoría de Fase 0.
  - **Archivos:** `BASELINE_AUDIT.md`, `CURRENT_STATE.md`,
    `TRACEABILITY_MATRIX.md`, `TECHNICAL_DEBT.md`, `RELEASE_READINESS.md`.
  - **Evidencia:** suite backend 408 PASS; ruff/mypy limpios; frontend 30 PASS.

- [ ] **V4-009** Normalizar IDs AC duplicados y referencias de TASKS.
- [ ] **V4-010** Elevar cobertura global a 90 % con módulos críticos ≥95 %.
- [ ] **V4-011** Benchmarks reproducibles 250k/500k/1M chunks y multi-worker.
- [ ] **V4-012** Detección semántica de contradicciones temporales.
- [ ] **V4-013** Ingesta multimodal de audio y vídeo con evidencia temporal.
- [ ] **V4-014** NLI/cross-encoder local real para respaldo semántico.
- [ ] **V4-015** Re-auditoría AppSec final y release gate completo.
