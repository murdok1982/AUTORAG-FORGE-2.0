# API CONTRACTS — `/api/v1`

- OpenAPI servido en `/api/v1/openapi.json` y `/docs` (solo loopback).
- Formato de error uniforme:
```json
{"error":{"code":"NOT_FOUND","message":"Document not found","details":{}}}
```
- Paginación: `?page=1&page_size=25` → `{"items":[],"total":0,"page":1,"page_size":25}` (`page_size` ≤ 100).
- Fechas ISO-8601 UTC. IDs string con prefijo (`doc_`, `chk_`, `job_`).
- Todas las rutas requieren loopback; las marcadas **[admin]** requieren `X-API-Token` si `AUTORAG_API_TOKEN` está definido.

## Documents
| Método | Ruta | Descripción |
|---|---|---|
| GET | `/documents` | Lista con `q,status,format,author,category,sort,page,page_size` |
| GET | `/documents/{doc_id}` | Ficha completa (metadatos, resumen, conteos, estado) |
| DELETE | `/documents/{doc_id}` **[admin]** | Borrado en cascada + outbox de limpieza |
| GET | `/documents/{doc_id}/chunks?page=` | Chunks con procedencia |
| GET | `/documents/{doc_id}/content?page=` | Texto por página (visor) |
| GET | `/documents/{doc_id}/file` | Archivo original inline (`application/pdf` etc.) |
| GET | `/documents/{doc_id}/assets/{sha256}` | Asset binario validado por hash |
| GET | `/documents/{doc_id}/export` | Dossier Markdown (`text/markdown`) |
| GET | `/documents/{doc_id}/citations/{chunk_id}` | Contexto para abrir cita en visor |

## Ingestion
| Método | Ruta | Descripción |
|---|---|---|
| POST | `/ingestion/upload` | multipart `file` (máx. `MAX_FILE_SIZE_MB`) → `{document, job, duplicate}` |
| GET | `/ingestion/jobs` | Jobs de ingesta con estado por etapa |
| POST | `/ingestion/scan-inbox` | Encola archivos de `inbox/` (no recursivo, saneado) |
| POST | `/ingestion/{doc_id}/reprocess` | Reencola pipeline completo |
| POST | `/ingestion/{doc_id}/cancel` | Cancelación cooperativa |
| GET | `/ingestion/events?job_id=` | Eventos de ingesta |

## Jobs
`GET /jobs` · `GET /jobs/stats` · `GET /jobs/{id}` · `POST /jobs/{id}/cancel` · `POST /jobs/{id}/retry` · `GET /jobs/{id}/stages`
WS: `/api/v1/ws` → eventos `{"type":"job","data":{...}}`, `{"type":"ingestion","data":{...}}`, `{"type":"resources","data":{...}}`.

## Chat / Reasoning
| Método | Ruta | Body / Respuesta |
|---|---|---|
| POST | `/chat/query` | `{question, mode, conversation_id?, scope?}` → `ChatResponse` |
| POST | `/chat/stream` | mismo body → SSE (`retrieval`, `tokens`, `citations`, `done`, `error`) |
| GET | `/conversations` · `GET /conversations/{id}` · `DELETE /conversations/{id}` | historial |
| GET | `/citations/{message_id}` | citas persistidas |

```json
// ChatResponse
{
  "message_id": "msg_...", "conversation_id": "conv_...",
  "mode": "HYBRID", "answer": "...", "answer_engine": "ollama|extractive_fallback",
  "citations": [{"citation_id":"CIT-001","doc_id":"doc_...","doc_title":"...",
                 "chapter":"...","page_start":25,"page_end":26,"chunk_id":"chk_...",
                 "excerpt":"...","score":0.83,"valid":true}],
  "retrieval": {"bm25":[...],"vector":[...],"fused":[...],"reranked":[...],
                "coverage":0.72,"invalid_citations":[]},
  "limitations": ["..."], "latency_ms": 812
}
```
`scope = {"doc_ids":[], "authors":[], "categories":[], "date_from":"", "date_to":""}`.
Modos: `HYBRID`, `GRAPH_SYNTHESIS`, `CONTRADICTIONS`, `SCOPED`.

## Graph / Entities / Relations
| Método | Ruta | Descripción |
|---|---|---|
| GET | `/graph?entity_type=&relation_type=&community=&limit=` | `{nodes:[{id,label,type,community,degree,confidence}],edges:[{id,source,target,type,confidence,doc_id}],stats}` |
| GET | `/graph/subgraph?entity_id=&depth=1..2` | Vecindario acotado |
| GET | `/graph/communities` | Comunidades + tamaño + top entidades |
| GET | `/graph/path?source=&target=` | Camino más corto con evidencia |
| GET | `/entities?q=&type=&page=` | Búsqueda de entidades |
| GET | `/entities/{id}` | Ficha + menciones + relaciones |
| GET | `/relations?type=&doc_id=&page=` | Relaciones con evidencia |
| POST | `/entities/{id}/merge` **[admin]** | Fusión auditada `{target_id}` |
| POST | `/entities/merges/{id}/revert` **[admin]** | Deshacer fusión |

## Insights / Master index
| Método | Ruta | Descripción |
|---|---|---|
| GET | `/insights?kind=&classification=` | Análisis cruzado persistido |
| GET | `/insights/contradictions` | Solo contradicciones/matizaciones |
| POST | `/insights/analyze` | `{doc_a, doc_b}` → clasificaciones con evidencia |
| GET | `/master-index` | Árbol de temas, autores, entidades puente, contradicciones |
| GET | `/master-index/topics/{id}` | Documentos y entidades del tema |

## Settings / System / Evaluation / Maintenance
| Método | Ruta | Descripción |
|---|---|---|
| GET | `/settings` | Configuración efectiva + modelo por rol |
| PATCH | `/settings` **[admin]** | Validación estricta; aplica cambios seguros |
| GET | `/system/health` | `{status, engines:{db,qdrant,ollama,ocr,vlm,worker}, models, resources}` |
| GET | `/system/info` · `/system/resources` · `/system/models` | hardware y modelos |
| GET | `/system/logs?lines=` | últimas líneas redactadas |
| POST | `/system/export-diagnostics` **[admin]** | ZIP con health, config (sin secretos), logs |
| GET | `/evaluation` · `/evaluation/{id}` | benchmarks |
| POST | `/evaluation/run` | `{name,dataset:[{query,relevant_chunk_ids}],top_k}` |
| POST | `/evaluation/dataset` | importar JSON/CSV validado |
| GET | `/maintenance/integrity` | checks SQLite/FTS/Qdrant/outbox |
| POST | `/maintenance/reconcile` **[admin]** | outbox + FTS + vectores |
| POST | `/maintenance/reindex` **[admin]** | `{doc_id?}` reindexado idempotente |
| POST | `/maintenance/rebuild-graph` **[admin]** | reconstrucción NetworkX/comunidades |
| POST | `/maintenance/backup` **[admin]** | snapshot + manifiesto |
| GET | `/maintenance/backups` | inventario |
| POST | `/maintenance/restore` **[admin]** | `{backup_id,target_dir}` solo directorio aislado |

## Códigos de error
`VALIDATION_ERROR(422)`, `NOT_FOUND(404)`, `UNSUPPORTED_MEDIA(415)`, `PAYLOAD_TOO_LARGE(413)`, `RATE_LIMITED(429)`, `MODEL_UNAVAILABLE(503)`, `CONFLICT(409)`, `INTERNAL(500)`, `UNAUTHORIZED(401)`.

---

## 5. ENDPOINTS DE HARDENING

### 5.1 Sesión
| Método | Ruta | Auth | Respuesta |
|---|---|---|---|
| POST | `/api/v1/session/login` | token (si configurado) o loopback | `{authenticated, csrf_token, expires_at, session_id, ttl_minutes, token_required}` + cookies |
| GET | `/api/v1/session` | cookie opcional | `{authenticated, token_required, expires_at, session_id, csrf_header, csrf_cookie}` |
| POST | `/api/v1/session/rotate` | cookie + CSRF | nueva sesión y CSRF |
| POST | `/api/v1/session/logout` | cookie + CSRF | `{authenticated:false, revoked}` |
| POST | `/api/v1/session/revoke-all` | admin | `{revoked}`; conserva la sesión actual |
| GET | `/api/v1/session/list` | admin | sesiones activas + stats |

Errores: `401 UNAUTHORIZED`, `403 FORBIDDEN` (CSRF/Origin), `429 RATE_LIMITED`.

### 5.2 Observabilidad y seguridad
| Método | Ruta | Respuesta |
|---|---|---|
| GET | `/api/v1/system/security` | `rate_limit`, `sessions`, `auth`, `bind`, `parser_sandbox` |
| GET | `/api/v1/system/history?limit=N` | `{items:[{captured_at,metrics}],samples,retention,interval_seconds}` |

### 5.3 Reglas de acceso
- Upload, scan-inbox, reprocess, cancel, job retry, borrado, settings, mantenimiento, backup/restore, merge/revert, evaluación synthetic y export requieren `require_admin`.
- Chat/consulta, lectura y validación de citas son de operador local.
- Toda mutación con `Origin` externo → 403 aunque sea loopback.

### 5.4 Diagnóstico
`POST /system/export-diagnostics` ahora incluye `history.json` y `security.json` (sin tokens; `api_token` se sustituye por `***`).

---

## 6. Contratos 3.0 (aditivos)

### 6.1 Evidencia en chat
`POST /api/v1/chat/query` y `POST /api/v1/chat/stream` (`done`):

```json
{
  "claims": [
    {
      "claim_id": "clm_...",
      "text": "...",
      "claim_type": "FACT|INFERENCE|HYPOTHESIS|CONTRADICTION|TEMPORAL_CLAIM|UNKNOWN",
      "status": "INSUFFICIENT_EVIDENCE|LEVEL1_SOURCE|LEVEL2_INTEGRITY|LEVEL3_SUPPORTED|LEVEL3_PARTIAL",
      "confidence": 0.0,
      "citation_ids": ["CIT-001"],
      "evidence": [{"citation_id": "CIT-001", "level": 3, "support": 0.82}],
      "method": "lexical_overlap"
    }
  ],
  "claim_summary": {"total": 1, "supported": 1, "partial": 0, "unsupported": 0, "coverage": 1.0}
}
```

`retrieval.plan` incluye `profile`, `steps`, `weights`, `reasons` y
`engine="heuristic-planner-v1"`.

### 6.2 Registry
| Método | Ruta | Contrato |
|---|---|---|
| GET | `/registry` | `{items, summary}` |
| GET | `/registry/{kind}/active` | `{kind, artifact}` |
| GET | `/registry/{kind}/history` | `{kind, items}` |
| POST | `/registry` | `{artifact}`; `409 CONFLICT` si cambia checksum de la misma versión |
| POST | `/registry/{kind}/activate` | `{active, previous, requires_reindex, note}` |

### 6.3 Memory
| Método | Ruta | Contrato |
|---|---|---|
| GET | `/memory` | `{items, stats}` |
| GET | `/memory/{id}` | `{memory, events}` |
| POST | `/memory` | `{memory}`; `422` sin `provenance.source` |
| DELETE | `/memory/{id}` | `{memory}` con `status="deleted"` |
| POST | `/memory/expire` | `{expired}` |
| POST | `/memory/feedback` | `{memory}` con `provenance.source="user_feedback"` |
