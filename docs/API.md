# API — AutoRAG-Forge 3.0

Base: `/api/v1` · OpenAPI JSON: `/api/v1/openapi.json` · Índice HTML: `/api/v1/docs`

- Todas las rutas escuchan en loopback por defecto.
- **[admin]** requiere `X-API-Token` si `AUTORAG_API_TOKEN` está definido; si está vacío, solo se permite desde loopback.
- Errores uniformes:

```json
{"error": {"code": "NOT_FOUND", "message": "Documento no encontrado", "details": {}}}
```

- Paginación: `?page=1&page_size=25` (máx. 100) → `{"items": [], "total": 0, "page": 1, "page_size": 25}`.
- Fechas ISO-8601 UTC; IDs con prefijo (`doc_`, `chk_`, `job_`, `conv_`, `msg_`).

## Respuestas y evidencia

`POST /chat/query` y `POST /chat/stream` devuelven, además de `citations`:

- `citation_verification[]`: resultado auditable por cita con `valid`,
  `source_valid`, `integrity_valid`, `excerpt_valid`, `page_valid`,
  `section_valid`, `scope_valid`, `semantic_support`, `rejection_code`,
  `rejection_reason` y `verified_at`. La integridad SHA-256 y el respaldo
  semántico son campos distintos.
- `claims[]`: afirmaciones atómicas con `claim_id`, `claim_text`, `claim_type`
  (`FACT`, `INFERENCE`, `HYPOTHESIS`, `CONTRADICTION`, `TEMPORAL_CLAIM`,
  `UNKNOWN`), `support_status` (`SUPPORTED`, `PARTIALLY_SUPPORTED`,
  `CONTRADICTED`, `INSUFFICIENT_EVIDENCE`, `UNVERIFIED`), `status` (nivel
  detallado legado), `confidence`, `citation_ids`/`evidence_ids`,
  `evidence[]`, `contradictions[]`, `decision_log[]` y
  `verification_method` (`lexical_overlap+bigram`).
- `claim_summary`: totales, cobertura, contradichas, no verificadas y nota de
  método.
- `retrieval.plan`: intención, complejidad, etapas activas, pesos y motivos.

Las citas se validan contra fuente, SHA-256 del chunk, extracto literal,
páginas, sección y scope. Los marcadores `CIT-*` inexistentes se neutralizan
como `[cita no verificada]` en consulta normal y SSE; `invalid_citations` los
enumera y `POST /citations/validate` devuelve el motivo persistido.

## Registro de artefactos (ENGINE 12)

| Método | Ruta | Descripción |
| --- | --- | --- |
| GET | `/registry` | Lista artefactos y resumen por tipo/estado |
| GET | `/registry/{kind}/active` | Artefacto activo del tipo |
| GET | `/registry/{kind}/history` | Historial de activaciones |
| POST | `/registry` **[admin]** | Registra un artefacto inmutable (checksum) |
| POST | `/registry/{kind}/activate` **[admin]** | Activa y permite rollback; marca `requires_reindex` |

## Memoria de conocimiento (ENGINE 10)

| Método | Ruta | Descripción |
| --- | --- | --- |
| GET | `/memory?kind=&q=` | Lista o busca memoria con estadísticas |
| GET | `/memory/{id}` | Entrada + eventos de auditoría |
| POST | `/memory` **[admin]** | Alta con `provenance.source` obligatorio y TTL opcional |
| DELETE | `/memory/{id}` **[admin]** | Olvido auditado |
| POST | `/memory/expire` **[admin]** | Expira entradas vencidas |
| POST | `/memory/feedback` **[admin]** | Feedback de recuperación con procedencia |

La memoria nunca se inyecta en el prompt ni se presenta como evidencia.

## Documentos

| Método | Ruta | Descripción |
| --- | --- | --- |
| GET | `/documents` | Filtros `q,status,format,author,category,sort,page,page_size` |
| GET | `/documents/{id}` | Ficha + capítulos, resúmenes, glosario, assets, entidades, insights |
| DELETE | `/documents/{id}` **[admin]** | Borrado en cascada + limpieza vectorial + auditoría |
| GET | `/documents/{id}/chunks` | Chunks con procedencia |
| GET | `/documents/{id}/content?page=` | Texto de una página |
| GET | `/documents/{id}/file` | Archivo original (inline para PDF/TXT/MD) |
| GET | `/documents/{id}/assets/{sha256}` | Asset validado por hash |
| GET | `/documents/{id}/citations/{chunk_id}` | Contexto para abrir una cita en el visor |
| GET | `/documents/{id}/export` | Dossier Markdown |

```bash
curl -s "http://127.0.0.1:8000/api/v1/documents?status=READY&page_size=10" | jq
curl -s -o dossier.md "http://127.0.0.1:8000/api/v1/documents/doc_xxx/export"
```

## Ingesta y cola

| Método | Ruta | Descripción |
| --- | --- | --- |
| POST | `/ingestion/upload` | `multipart/form-data` campo `file` (+ `category` opcional) |
| GET | `/ingestion/formats` | Formatos y límites |
| POST | `/ingestion/scan-inbox` | Encola archivos de `inbox/` |
| POST | `/ingestion/{doc_id}/reprocess` | Reencola el pipeline completo |
| POST | `/ingestion/{doc_id}/cancel` | Cancelación cooperativa |
| GET | `/ingestion/jobs` | Jobs con etapas |
| GET | `/ingestion/events?job_id=` | Eventos de ingesta |
| GET | `/jobs` · `/jobs/stats` · `/jobs/{id}` | Cola |
| POST | `/jobs/{id}/cancel` · `/jobs/{id}/retry` | Control |

```bash
curl -F "file=@manual.pdf" http://127.0.0.1:8000/api/v1/ingestion/upload
```

Respuesta `201` (nuevo) o `200` con `duplicate=true` si el SHA-256 ya existe.

## Chat y citas

| Método | Ruta | Descripción |
| --- | --- | --- |
| POST | `/chat/query` | Respuesta completa |
| POST | `/chat/stream` | SSE |
| GET | `/conversations` · `/conversations/{id}` · DELETE | Historial |
| GET | `/citations/{message_id}` | Citas persistidas |
| POST | `/citations/validate` | Revalidación de citas de mensajes |

```json
// POST /chat/query
{
  "question": "¿Qué documentos se contradicen sobre GraphRAG?",
  "mode": "CONTRADICTIONS",
  "conversation_id": "conv_opcional",
  "scope": {
    "doc_ids": ["doc_..."],
    "authors": [],
    "categories": [],
    "date_from": null,
    "date_to": null
  }
}
```

Modos: `HYBRID`, `GRAPH_SYNTHESIS`, `CONTRADICTIONS`, `SCOPED`.

Respuesta:

```json
{
  "message_id": "msg_...",
  "conversation_id": "conv_...",
  "answer": "…",
  "answer_engine": "ollama | extractive_fallback | guard-no-evidence",
  "model": "qwen2.5:14b | extractive-v1",
  "citations": [
    {
      "citation_id": "CIT-001",
      "doc_id": "doc_...",
      "doc_title": "…",
      "chapter": "…",
      "page_start": 25,
      "page_end": 26,
      "chunk_id": "chk_...",
      "excerpt": "…",
      "score": 0.83,
      "valid": true
    }
  ],
  "retrieval": {
    "bm25": [{"chunk_id": "…", "doc_id": "…", "score": 1.2, "page": 12}],
    "vector": [{"chunk_id": "…", "score": 0.81}],
    "fused": [{"chunk_id": "…", "score": 0.03}],
    "coverage": 0.72,
    "graph_used": false,
    "warnings": []
  },
  "limitations": ["…"],
  "latency_ms": 812,
  "coverage": 0.72
}
```

### Contrato SSE

```text
event: retrieval
data: {"bm25": [...], "vector": [...], "fused": [...], "coverage": 0.72, ...}

event: tokens
data: {"text": " fragmento "}

event: citations
data: {"items": [ ...citas verificadas... ]}

event: done
data: {"message_id": "msg_...", "conversation_id": "conv_...", "answer": "…",
       "engine": "extractive_fallback", "coverage": 0.72, "limitations": [...],
       "invalid_citations": [], "latency_ms": 420}

event: error
data: {"message": "…", "code": "…"}
```

El cliente debe reemplazar el texto acumulado por `done.answer` (puede contener citas invalidadas eliminadas).

## Grafo, entidades y relaciones

| Método | Ruta | Descripción |
| --- | --- | --- |
| GET | `/graph` | Nodos/aristas con filtros `entity_type,relation_type,community,q,as_of,limit` |
| GET | `/graph/subgraph?entity_id=&depth=1..2&as_of=` | Vecindario |
| GET | `/graph/communities` | Comunidades + miembros |
| POST | `/graph/communities/rebuild` **[admin]** | Recalcular |
| GET | `/graph/path?source=&target=` | Camino más corto con evidencia |
| GET | `/graph/centrality` | Centralidad y puentes |
| GET | `/entities?q=&type=&page=` | Búsqueda |
| GET | `/entities/{id}` | Ficha + menciones + relaciones + documentos |
| GET | `/entities/{id}/history?limit=` | Cronología de relaciones y afirmaciones con validez |
| GET | `/relations?as_of=` | Relaciones filtradas por fecha de corte |
| PATCH | `/relations/{id}/validity` **[admin]** | Fija `valid_from`/`valid_to` |
| PATCH | `/claims/{id}/validity` **[admin]** | Fija validez de una afirmación |
| POST | `/entities/{id}/merge` **[admin]** | Fusión reversible |
| POST | `/entities/merges/{merge_id}/revert` **[admin]** | Deshacer |
| GET | `/relations?type=&doc_id=` | Relaciones con evidencia |

## Insights e índice maestro

| Método | Ruta | Descripción |
| --- | --- | --- |
| GET | `/insights` | Filtros `kind,classification,doc_id` |
| GET | `/insights/contradictions` | Contradicciones y matizaciones |
| POST | `/insights/analyze` **[admin]** | `{doc_a, doc_b}` análisis cruzado |
| GET | `/master-index` | Taxonomía, puentes, contradicciones, autores |
| GET | `/master-index/topics/{id}` | Documentos/entidades del tema |

## Sistema y configuración

| Método | Ruta | Descripción |
| --- | --- | --- |
| GET | `/system/health` | Estado de motores y degradaciones |
| GET | `/system/dashboard` | Métricas agregadas reales |
| GET | `/system/info` · `/system/resources` · `/system/models` | Hardware, modelos, embeddings |
| GET | `/system/integrity` | SQLite/FTS/Qdrant/outbox |
| GET | `/system/logs?lines=` | Logs redactados |
| POST | `/system/export-diagnostics` **[admin]** | ZIP con health/config/logs sin secretos |
| GET | `/system/paths` | Rutas de almacenamiento |
| GET | `/settings` | Configuración efectiva |
| PATCH | `/settings` **[admin]** | Validación estricta (modelos instalados, perfiles, top_k) |
| POST | `/settings/models/refresh` **[admin]** | Redescubrir modelos |
| POST | `/settings/embeddings/reload` **[admin]** | Recargar embedder (requiere reindexado si cambia) |

## Evaluación

| Método | Ruta | Descripción |
| --- | --- | --- |
| GET | `/evaluation` · `/evaluation/{id}` | Historial y detalle |
| GET | `/evaluation/metrics` | Definiciones |
| GET | `/evaluation/compare?first=&second=` | Delta entre ejecuciones |
| POST | `/evaluation/run` **[admin]** | `{name,dataset,top_k,generate_answers}` |
| POST | `/evaluation/synthetic` | Dataset desde un documento |
| POST | `/evaluation/validate` | Validar dataset |

## Mantenimiento y backup

| Método | Ruta | Descripción |
| --- | --- | --- |
| GET | `/maintenance/integrity` | Reconciliación + integrity_check |
| POST | `/maintenance/reconcile` **[admin]** | Outbox + FTS + conteos |
| POST | `/maintenance/reindex` **[admin]** | `{doc_id?, limit_documents}` |
| POST | `/maintenance/rebuild-graph` **[admin]** | Comunidades + índice maestro |
| POST | `/maintenance/backup` **[admin]** | Snapshot + manifiesto + verificación |
| GET | `/maintenance/backups` · `/{id}` | Inventario y verificación |
| POST | `/maintenance/restore` **[admin]** | `{backup_id, target_dir}` aislado |
| POST | `/maintenance/vacuum` **[admin]** | Compactar SQLite |
| GET | `/maintenance/dlq` | Dead-letter queue |

## WebSocket

`ws://127.0.0.1:8000/api/v1/ws` emite:

```json
{"type": "hello|job|ingestion|resources|ping", "ts": "…", "data": {…}}
```

## Códigos de error

| Código | HTTP | Cuándo |
| --- | --- | --- |
| `VALIDATION_ERROR` | 422 | Esquema/valores inválidos |
| `NOT_FOUND` | 404 | Recurso inexistente |
| `UNSUPPORTED_MEDIA` | 415 | Magic bytes/extensión no soportados |
| `PAYLOAD_TOO_LARGE` | 413 | Tamaño o descompresión excesivos |
| `RATE_LIMITED` | 429 | Límite por IP/grupo (`Retry-After`) |
| `UNAUTHORIZED` | 401 | Token admin ausente/incorrecto |
| `MODEL_UNAVAILABLE` | 503 | Ollama/modelo no disponible |
| `CONFLICT` | 409 | Estado incompatible |
| `INTERNAL` | 500 | Error interno (sin stack trace al cliente) |

## Límites

- Upload: `MAX_FILE_SIZE_MB` (200 por defecto); ratio de compresión `MAX_DECOMPRESSION_RATIO`.
- Rate limit por defecto: 120 req/min; upload 20/min; chat 30/min; admin 30/min.
- Chat: pregunta ≤ 4 000 caracteres; scope ≤ 50 documentos.
- Evaluación: ≤ 200 consultas por ejecución.

## Sesión administrativa y seguridad (hardening 2026-11-27)

| Método | Ruta | Auth | Descripción |
| --- | --- | --- | --- |
| POST | `/session/login` | token (si configurado) o loopback | Canjea token por cookies `autorag_session` (HttpOnly) y `autorag_csrf`; devuelve `csrf_token`, `expires_at`, `session_id` |
| GET | `/session` | cookie opcional | Estado de sesión (nunca devuelve el token de sesión) |
| POST | `/session/rotate` | cookie + `X-CSRF-Token` | Rota sesión y CSRF; invalida el anterior |
| POST | `/session/logout` | cookie + `X-CSRF-Token` | Revoca la sesión y borra cookies |
| POST | `/session/revoke-all` | admin | Revoca todas las sesiones salvo la actual |
| GET | `/session/list` | admin | Sesiones activas y estadísticas |
| GET | `/system/security` | — | Rate limit, sesiones, bind y sandbox |
| GET | `/system/history?limit=N` | — | Histórico de métricas (retención 5000) |

Reglas:
- Las mutaciones con `Origin` externo se rechazan (403), incluso desde loopback.
- Las mutaciones autenticadas por cookie exigen `X-CSRF-Token`; `X-API-Token` sigue válido para CLI.
- Upload/scan/reprocess/cancel/jobs/borrado/settings/mantenimiento/backup/restore/merge/evaluación synthetic requieren admin.
- Errores añadidos: `FORBIDDEN` (403, CSRF/Origin).
