# Arquitectura — AutoRAG-Forge 3.0

## 1. Visión general

Monolito modular, un único proceso Python propietario de SQLite y Qdrant embebido. Los motores se comunican mediante contratos tipados (`app/contracts.py`) y servicios inyectados en `ServiceContainer`. El frontend consume exclusivamente la API REST/SSE.

```mermaid
flowchart TB
    subgraph UI["Frontend · React 18 + TS"]
      V1[Dashboard] & V2[Ingesta] & V3[Chat] & V4[Biblioteca] & V5[Grafo] & V6[Índice] & V7[Control]
    end
    UI -->|REST + SSE| API["FastAPI /api/v1"]
    API --> SEC["Middleware seguridad<br/>CSP · CORS · rate limit · host · token"]
    SEC --> SERVICES["ServiceContainer"]
    SERVICES --> ING["IngestionService"]
    SERVICES --> RAG["RagService"]
    SERVICES --> EVAL["EvaluationService"]
    SERVICES --> BACKUP["BackupService"]
    SERVICES --> WORKER["Worker + PipelineRunner"]
    ING --> VAL["Validadores<br/>magic bytes · SHA-256 · zip/XML"]
    VAL --> PARSERS["Parsers<br/>PyMuPDF · ebooklib · python-docx"]
    PARSERS --> OCR["RapidOCR selectivo"]
    PARSERS --> ASSETS["Assets SHA-256"]
    WORKER --> DB[("SQLite WAL<br/>+ FTS5")]
    WORKER --> VEC[("Qdrant local")]
    WORKER --> GRAPH["GraphService / NetworkX"]
    WORKER --> LLM["OllamaClient"]
    RAG --> DB & VEC & GRAPH & LLM
    EVAL --> RAG
    BACKUP --> DB & VEC
```

## 2. Estructura de módulos

```text
backend/app/
  main.py              app factory, lifespan, middlewares, SPA
  config.py            Settings (pydantic-settings), rutas, validaciones
  bootstrap.py         construcción/arranque de servicios (worker, watcher, RAG…)
  contracts.py         modelos de dominio compartidos
  core/                container, errors, logging, events, utils, security
  db/                  conexión WAL, migraciones, repositorios
  vector/              embeddings, Qdrant, outbox
  llm/                 Ollama, prompts, rerank, visión
  ingestion/           validadores, parsers, OCR, assets, servicio
  pipeline/            chunking, indexing, runner 9 etapas, worker, watcher, summarize, crosslink
  graph/               extractor, resolver, builder, ingest, analysis
  rag/                 retrieval, citations, answer, service, schemas
  evaluation/          metrics, runner
  backup/              service, cli
  resources/           manager de hardware/perfiles
  api/                 deps, router, routes/*, ws, sse
  security/            headers, rate_limit
```

**Regla de dependencias:** `api → services → repositories/engines`. Los routers no importan motores directamente; los motores no importan routers. No hay ciclos.

## 3. Persistencia

### SQLite (fuente de verdad)

- `PRAGMA journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout=8000`.
- Una conexión por operación (segura entre hilos del threadpool).
- Migraciones SQL versionadas con checksum (`schema_migrations`).
- FTS5 con triggers `AFTER INSERT/DELETE/UPDATE` sobre `chunks`.
- Tablas principales: `documents`, `chunks`, `chapters`, `chunk_history`, `chapter_history`, `jobs`, `job_stages`, `outbox`, `entities`, `relations`, `claims`, `insights`, `communities`, `conversations`, `messages`, `citations`, `evaluations`, `audit_log`, `settings`, `index_versions`.
- `documents.chunk_generation` identifica la generación activa; `chunk_history`
  conserva las anteriores para rollback y poda.
- Esquema completo en [`.factory/DATA_MODEL.md`](../.factory/DATA_MODEL.md).

### Qdrant local

- `QdrantClient(path="storage/qdrant_db")`.
- Colección por versión de embeddings: `chunks_<modelo>_<dim>`.
- Puntos deterministas: UUIDv5 derivado de `chunk_id`; el payload conserva el `chunk_id` original.
- Upserts y borrados se registran primero en `outbox` (SQLite) y se aplican de forma idempotente. Cada operación lleva clave de idempotencia, `doc_id`, generación, lease, `next_retry_at` y `max_attempts`; los fallos persistentes pasan a DLQ.
- La escritura de una nueva generación de chunks es transaccional: se archiva la anterior en `chunk_history`, se sustituye y solo entonces se activa; una interrupción conserva la generación previa.

### Assets y biblioteca

- Copia inmutable: `storage/library/<sha[:2]>/<sha>.<format>` con permisos 0400 cuando el FS lo permite.
- Figuras: `storage/assets/<sha256>/image.<ext>`, deduplicadas por hash.
- El servido de assets exige que el SHA pertenezca al documento y coincide con el archivo en disco.

## 4. Pipeline de 9 etapas

| # | Etapa | Persistencia | Idempotencia |
| --- | --- | --- | --- |
| 1 | VALIDATE | doc → PROCESSING | hash del archivo verificado |
| 2 | PARSE | `storage/tmp/parsed/<doc>.json`, assets, metadatos | parser versionado |
| 3 | CHUNK | chunks + chapters + FTS, generación atómica | `chunk_id` determinista; generación versionada |
| 4 | INDEX | outbox → Qdrant, `embedding_version` y digest | upsert por UUID determinista; lote validado |
| 5 | CROSSLINK | `crosslinks` | UNIQUE(chunk_a, chunk_b) canónico |
| 6 | GRAPH | entidades, relaciones, claims | borrado previo por documento |
| 7 | SUMMARIZE | summaries, glosario, topics | reemplazo por doc/kind |
| 8 | CROSS_ANALYZE | insights | reemplazo del par de documentos |
| 9 | MASTER_INDEX | comunidades, master index, READY | verificación de integridad |

Cada etapa registra estado, intento, tiempos, versión y checkpoint en `job_stages`. Un job reanudado omite etapas `done` cuya versión no cambió. Si cambia el parser, el chunking o el modelo de embeddings, la etapa correspondiente se reejecuta.

**Verificación previa a READY:** chunks > 0, FTS = SQLite, outbox pendiente = 0 y puntos Qdrant = chunks. Si falla, el job no se marca completado.

## 5. Cola y resiliencia

- `jobs`: estados `queued`, `running`, `completed`, `failed`, `cancelled`, `dead`.
- Claim atómico dentro de transacción `BEGIN IMMEDIATE`; lease y heartbeat cada lease/3.
- `recover_expired()` devuelve jobs huérfanos a la cola o los envía a DLQ según intentos.
- Backoff exponencial acotado; `dead_letters` conserva payload y error.
- Cancelación cooperativa comprobada entre etapas; el worker marca `CANCELLED`.
- Semáforos: `MAX_CONCURRENT_JOBS` y `MAX_CONCURRENT_LLM_CALLS`.
- Backpressure por RAM/disco antes de reclamar jobs.

## 5.bis Ingeniería de evidencia y planificación (3.0)

- `app/rag/planner.py`: analiza intención/complejidad y decide etapas de
  recuperación con motivos auditables. No cambia pesos sin evidencia medida.
- `app/rag/claims.py`: divide respuestas en afirmaciones atómicas y verifica
  existencia (nivel 1), integridad SHA-256 (nivel 2) y respaldo léxico
  (nivel 3). Una afirmación sin evidencia queda `INSUFFICIENT_EVIDENCE`.
- `app/rag/citations.py`: neutraliza todo `CIT-*` no verificado; consulta normal
  y SSE comparten `RagService._finalize()`.
- `app/db/repositories/registry.py` (migración 005): artefactos inmutables por
  checksum, activación y rollback; `requires_reindex` para embeddings.
- `app/db/repositories/memory.py` (migración 006): memoria con procedencia
  obligatoria, TTL y auditoría; nunca se inyecta como contexto del LLM.

## 6. Retrieval y reasoning

1. **BM25** sobre FTS5 (consulta saneada, tokens OR con prefijo).
2. **Vectorial** con embedding de la consulta y filtros de scope.
3. **RRF** (`k=60`) determinista con desempate por `chunk_id`.
4. **Rerank** opcional (heurístico de cobertura o listwise con Ollama si hay modelo).
5. **GraphRAG**: entidades de la pregunta → subgrafo 1–2 saltos → chunks con menciones.
6. **Citas**: excerpt literal del chunk, páginas, sección, documento, versión y SHA-256; revalidación canónica con motivo de rechazo (`CitationVerificationResult`).
7. **Generación**: Ollama con prompt endurecido; si no hay, síntesis extractiva con marcadores `[CIT-XXX]`.
8. **Persistencia**: mensajes + citas + métricas de retrieval.

Sin evidencia se responde `guard-no-evidence`; nunca se inventa una respuesta.

## 7. Grafo

- Extracción LLM JSON validada por Pydantic o heurística real (entidades capitalizadas/acrónimos, patrones causales, claims).
- Resolución: normalización, alias, coincidencia exacta, similitud (SequenceMatcher) y tipo compatible; no fusiona ambiguos por un umbral ciego.
- Fusiones manuales reversibles con snapshot de menciones/relaciones afectadas (`entity_merges`).
- NetworkX reconstruible desde SQLite para comunidades (greedy modularity), centralidad, puentes, caminos y subgrafos.
- Toda mención/relación/claim conserva `doc_id`, `chunk_id`, página, excerpt, confianza, extractor y fecha.

## 8. Evaluación

- Métricas por fórmula: Recall@K, Precision@K, MRR, nDCG@K, citation accuracy.
- Dataset validado contra chunks existentes; resultados persistidos por consulta.
- Comparación entre ejecuciones con delta por métrica.
- Los datasets sintéticos usan chunks reales; no sustituyen una evaluación humana.

## 9. Backup y recuperación

- Pausa de la cola y espera a que no haya jobs `running`.
- `sqlite3.Connection.backup()` + `wal_checkpoint(TRUNCATE)` + `journal_mode=DELETE` en la copia.
- Copia de `library/` y `assets/`; snapshot lógico Qdrant a JSONL.
- Manifiesto SHA-256 por archivo, conteos y verificación de integridad.
- Restore **solo** en `storage/backups/restore/<nombre>`; valida hashes y reproduce documentos/chunks/grafo. La instalación activa no se toca.

## 10. Degradación y versionado

| Capacidad | Si falta | Declaración |
| --- | --- | --- |
| Ollama | embeddings hash + respuesta extractiva | `/system/health`, cada respuesta, UI |
| OCR | parseo sin texto OCR; error si no hay texto | warnings del documento |
| VLM | assets sin descripción visual | health + `document_assets` |
| Qdrant | índice léxico operativo; outbox pendiente | health `degraded` |
| Reranker | heurístico de cobertura | UI de configuración |

Cambiar dimensión/modelo de embeddings:

1. Se crea una colección nueva `chunks_<modelo>_<dim>`.
2. Se reindexa el corpus (explícito).
3. Se verifica conteo SQLite/FTS/Qdrant.
4. Se activa la nueva versión en `index_versions`.
5. La anterior se conserva para rollback.

## 11. Decisiones arquitectónicas

Ver [`.factory/DECISIONS.md`](../.factory/DECISIONS.md) (ADR-001 a ADR-013), incluyendo PyMuPDF vs Docling, un solo proceso Qdrant, SQLite sin ORM, degradación determinista, Node/venv en ext4 y backup con SQLite API.
