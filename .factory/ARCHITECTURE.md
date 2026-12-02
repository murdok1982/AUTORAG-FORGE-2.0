# ARCHITECTURE — AUTORAG-FORGE 2.0

## 1. Principios arquitectónicos
1. **Monolito modular**: un único proceso Python (uvicorn, 1 worker) es el propietario exclusivo de SQLite y del almacenamiento embebido Qdrant. Los jobs corren como tareas asyncio dentro del mismo proceso; esto elimina la concurrencia multiproceso sobre Qdrant local.
2. **SQLite como fuente de verdad**: documentos, chunks, grafo, cola, outbox y auditoría viven en `storage/app.db`. Qdrant y NetworkX son índices/representaciones reconstruibles.
3. **Contratos primero**: cada motor expone funciones tipadas y modelos Pydantic en `app/contracts.py`; los routers solo orquestan servicios.
4. **Idempotencia**: toda etapa usa claves deterministas (`sha256`, `chk_<hash>`, `point_id=chunk_id`) y registra versión de parser/chunking/embedding.
5. **Degradación honesta**: Ollama, OCR y VLM son capacidades detectadas. Si faltan, se activa una alternativa real (embedding determinista, texto sin OCR, extracción heurística) y el estado se publica en health.

## 2. Estructura del repositorio
```text
backend/app/
  main.py                 # app factory, lifespan (DB, contenedor, worker), middleware
  config.py               # Settings (pydantic-settings), rutas absolutas
  dependencies.py         # inyección del contenedor
  contracts.py            # modelos de dominio compartidos
  core/
    container.py          # ServiceContainer: db, vector, llm, services, worker
    errors.py             # AppError + handlers uniformes
    logging.py            # logging JSON + redacción
    security.py           # sanitización, validación de archivos, rate limit, tokens
    events.py             # bus de eventos (WS/SSE)
  db/
    connection.py         # conexión WAL, FK, helpers, transacciones
    migrations/           # 001_init.sql, 002_...
    migrate.py            # runner versionado
    repositories/         # documents, chunks, jobs, graph, chat, settings, ...
  vector/
    store.py              # QdrantVectorStore (local path) + fallback NullStore
    embeddings.py         # OllamaEmbedder + HashingEmbedder + batch/versionado
    outbox.py             # patrón outbox + worker de reconciliación
  llm/
    ollama.py             # cliente async (tags, embed, chat, generate, vision)
    prompts.py            # plantillas con delimitación anti-inyección
    rerank.py             # reranker local (Ollama o heurístico)
  ingestion/
    registry.py           # detección por magic bytes -> parser
    validators.py         # tamaño, ratio, sanitización, sha256, zip/xml safety
    parsers/              # pdf.py, epub.py, docx.py, text.py, markdown.py
    ocr.py                # RapidOCR opcional + detección de páginas escaneadas
    assets.py             # extracción de imágenes a storage/assets/<sha256>/
  pipeline/
    stages.py             # 9 etapas + versiones
    runner.py             # ejecuta/reanuda pipeline por job
    chunking.py           # chunker semántico con procedencia
    crosslink.py          # enlaces interdocumentales
  graph/
    extractor.py          # LLM JSON o heurístico
    resolver.py           # normalización, alias, similitud, merges auditables
    builder.py            # persistencia, NetworkX, comunidades, centralidad
    analysis.py           # claims, coincidencias/contradicciones
  rag/
    retrieval.py          # BM25 (FTS5), vector, RRF, rerank, scope
    citations.py          # construcción + validación estricta
    answer.py             # generación Ollama o sintetizador extractivo
    service.py            # modos HYBRID/GRAPH_SYNTHESIS/CONTRADICTIONS/SCOPED
  evaluation/
    metrics.py            # recall/precision/mrr/ndcg/citation quality
    runner.py             # datasets, benchmarks, persistencia
  resources/
    manager.py            # RAM/CPU/disco/modelos, perfiles ECO/BALANCED/PERFORMANCE/MANUAL
  backup/
    service.py            # snapshot consistente, manifiesto, restore aislado
  security/
    headers.py, rate_limit.py, audit.py
  observability/
    health.py, diagnostics.py
  api/
    deps.py, router.py
    routes/{documents,ingestion,jobs,chat,conversations,citations,graph,entities,
            relations,insights,master_index,settings,system,evaluation,maintenance}.py
    ws.py, sse.py
```

## 3. Contratos de motores
| Motor | Entrada | Salida | Persistencia |
|---|---|---|---|
| 01 Ingestion | archivo + metadatos | `ParsedDocument` (bloques con página, tipo, bbox) | documents/chapters/assets |
| 02 Indexing | `ParsedDocument` | chunks + puntos vectoriales | chunks, chunks_fts, qdrant, outbox |
| 03 Graph | chunks + entidades | entidades/relaciones/claims/comunidades | entities/relations/claims/... |
| 04 Reasoning | consulta + modo + scope | respuesta + citas + métricas recuperación | messages/citations |
| 05 Evaluation | dataset + config | métricas por consulta y agregadas | evaluations/eval_results |
| 06 Orchestrator | jobs | estado de etapas, leases, eventos | jobs/job_stages/dead_letters |

## 4. Flujo de ingesta (9 etapas)
1. **VALIDATE**: magic bytes, tamaño, extensión, nombre sanitizado, SHA-256, duplicado, copia inmutable en `storage/library/<sha>`.
2. **PARSE_OCR**: parser por formato; OCR selectivo por página si `chars < OCR_MIN_CHARS_PER_PAGE`; assets extraídos; VLM opcional.
3. **CHUNK**: divisiones por capítulo/sección/párrafo/tabla/fórmula/figura; ventana con solape para texto; tablas y fórmulas indivisibles.
4. **EMBED_INDEX**: embeddings por lote; upsert Qdrant; chunks + FTS5 en SQLite; outbox.
5. **CROSSLINK**: vecinos semánticos entre documentos distintos con umbral; evidencia.
6. **GRAPH_EXTRACT**: entidades, relaciones, claims con procedencia y confianza.
7. **SUMMARIZE**: resumen ejecutivo, capítulos, glosario, tesis, temas (map-reduce si > N chunks).
8. **CROSS_ANALYZE**: comparación de claims con documentos relacionados; clasificación.
9. **MASTER_INDEX**: actualización de temas, puentes, comunidades; verificación de integridad -> `READY`.

Cada etapa registra `status/attempt/checkpoint/duration/version` en `job_stages`. Si las entradas y versiones no cambiaron, se omite (idempotencia).

## 5. Concurrencia y recuperación
- Cola SQLite: `jobs(status, priority, lease_owner, lease_expires_at, heartbeat_at, cancel_requested)`.
- Worker loop: reclama con `UPDATE ... WHERE status='queued'` transaccional; heartbeat cada `lease/3`; recupera leases vencidos; reintentos con backoff; DLQ tras `JOB_RETRY_LIMIT`.
- Semáforos: `asyncio.Semaphore(MAX_CONCURRENT_JOBS)` y `(MAX_CONCURRENT_LLM_CALLS)`.
- Cancelación cooperativa comprobada entre etapas y antes de cada lote.
- Arranque: `requeue_stale_jobs()` + reconciliación de outbox + verificación de colección.

## 6. Recuperación y versionado de índices
- `index_versions(kind, version, collection, dim, model, status)`.
- Embeddings versionados por `model@dim`; cambio de dimensión -> nueva colección `chunks_v<n>_<dim>`, reindexado, verificación de conteo, activación atómica en settings, rollback conservando la anterior.
- Reconciliación compara count(SQLite chunks activos) vs count(Qdrant) y outbox pendiente.

## 7. Seguridad (resumen; detalle en SECURITY_MODEL.md)
- Bind loopback, CORS explícito, cabeceras CSP, rate limit por IP+endpoint, token admin opcional.
- Validación de archivos por magic bytes, límites de tamaño/descompresión, XML sin entidades externas (defusedxml/parser seguro), nombres UUID, resolución de rutas con `Path.resolve().is_relative_to(STORAGE)`.
- Documentos delimitados como datos no confiables en prompts; sin herramientas ni ejecución inducida.
- Citas revalidadas contra `chunks.content` y `content_hash`.
- Auditoría en `audit_log`; logs con redacción de tokens/rutas de usuario.

## 8. Escalabilidad
- Un proceso, N jobs; escala vertical. Para >100k chunks se recomienda Qdrant server local (mismo host) — cambio aislado en `vector/store.py`.
- Índices SQLite en `doc_id`, `status`, `sha256`, `chunk_id`, `entity type`, `relation type`.
- Chunking y embeddings por lotes con backpressure según perfil de recursos.

## 9. Decisiones de entorno (ver DECISIONS.md)
- Python 3.12 vía `uv` (el sistema tiene 3.14; numerosas ruedas científicas aún no lo soportan).
- PyMuPDF como parser PDF primario; Docling opcional si está instalado (coste >2 GB y sin GPU).
- Node local en `tools/node` si no existe en el sistema.

---

## 10. HARDENING 2026-11-27 — CAMBIOS DE ARQUITECTURA

### 10.1 Nuevos módulos
```
backend/app/core/net.py                  validación estricta de URLs loopback (anti-SSRF)
backend/app/db/repositories/sessions.py  sesiones admin (solo hashes) + CSRF
backend/app/api/routes/session.py        login/logout/rotate/revoke/status
backend/app/ingestion/sandbox.py         subproceso de parsing con rlimits/timeout
backend/app/ingestion/parser_worker.py   worker aislado (entrada/salida JSON)
backend/app/observability/history.py     histórico local de métricas acotado
backend/app/db/migrations/003_admin_sessions.sql
backend/app/db/migrations/004_metric_samples.sql
```

### 10.2 Flujo de autenticación
```
Navegador --token--> POST /session/login
          <-- Set-Cookie autorag_session (HttpOnly, SameSite=Strict)
          <-- Set-Cookie autorag_csrf  (legible, mismo origen)
Mutación --> Cookie + X-CSRF-Token --> require_admin()
             ├─ token header válido (CLI) .......... OK
             ├─ cookie válida + hash CSRF .......... OK
             └─ loopback sin token (modo local) .... OK
             + Origin permitido en TODA mutación
```

### 10.3 Flujo de parsing aislado
```
PipelineRunner._stage_parse
  └─ parse_in_sandbox(fmt, ruta, settings)
       └─ Popen(python -m app.ingestion.parser_worker, start_new_session=True)
            ├─ setrlimit(AS, CPU, NOFILE, FSIZE)
            ├─ parser real (PDF/EPUB/DOCX/TXT/MD + OCR)
            └─ JSON acotado en temp privado
       ├─ timeout → killpg(SIGKILL)
       └─ rmtree(temp) siempre
```

### 10.4 Invariantes de recuperación
1. El scope se resuelve a IDs de documento en SQLite.
2. BM25 y Qdrant reciben `doc_ids`.
3. El fallback LIKE incluye `doc_id IN (...)`.
4. Tras la fusión se aplica `_apply_scope()` en memoria.
5. Vecinos, GraphRAG y rerank solo pueden operar sobre `chunk_map` autorizado.
6. Las citas se validan contra el chunk persistido y su SHA-256.

### 10.5 Middleware (orden de ejecución)
`OriginValidation → SecurityHeaders → HostValidation → RateLimit → CORS → app`.
Las mutaciones con `Origin` no permitido se rechazan antes de tocar la lógica.

---

## 11. Ampliación 3.0 (2026-12-02)

| Módulo | Responsabilidad | Integración |
|---|---|---|
| `rag/planner.py` | Perfil de consulta y plan de recuperación justificado | `RagService._plan` → `RetrievalService.retrieve(plan=…)` → `retrieval.plan` |
| `rag/claims.py` | Claims atómicos + verificación niveles 1/2/3 | `RagService._finalize` → `ChatAnswer.claims` y `messages.meta` |
| `ingestion/parsers/structured.py` | HTML/CSV/JSON/XML/XLSX/PPTX | `parsers/registry.py` → sandbox → pipeline |
| `db/repositories/registry.py` | Artefactos inmutables, activación y rollback | `container.artifacts`, `/registry` |
| `db/repositories/memory.py` | Memoria con procedencia, TTL y auditoría | `container.memory`, `/memory`; no se inyecta al LLM |

### 11.1 Invariantes nuevos
1. Un marcador `CIT-*` que no resuelve a una cita validada se neutraliza y nunca
   se sustituye por otra cita.
2. Query normal y SSE comparten el mismo post-proceso de citas/claims.
3. Una afirmación sin evidencia verificable no puede ser `FACT`.
4. El nivel 3 se etiqueta `lexical_overlap`; no se presenta como NLI.
5. Un artefacto registrado es inmutable; cambiar configuración exige versión nueva.
6. La memoria no es evidencia: no entra en el contexto del LLM.
7. Los parsers estructurados validan contenido y aplican límites explícitos.
