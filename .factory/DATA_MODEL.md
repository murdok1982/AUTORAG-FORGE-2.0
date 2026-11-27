# DATA MODEL — AUTORAG-FORGE 2.0

SQLite en `storage/app.db`. `PRAGMA journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout=5000`, `synchronous=NORMAL`. Migraciones versionadas en `backend/app/db/migrations/NNN_*.sql` aplicadas por `schema_migrations`.

## 1. Documentos e ingesta
```sql
documents(
  id TEXT PK, sha256 TEXT UNIQUE NOT NULL, title TEXT NOT NULL, author TEXT,
  language TEXT, format TEXT NOT NULL, category TEXT, published_at TEXT,
  file_path TEXT NOT NULL, file_size INTEGER NOT NULL, page_count INTEGER DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'QUEUED',          -- QUEUED|PROCESSING|READY|ERROR|CANCELLED|DUPLICATE
  duplicate_of TEXT REFERENCES documents(id),
  summary TEXT, cover_path TEXT,
  parser_version TEXT, chunking_version TEXT, embedding_version TEXT,
  metadata_json TEXT NOT NULL DEFAULT '{}', error TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
document_versions(id TEXT PK, doc_id TEXT REF, version INTEGER, sha256 TEXT,
  parser_version TEXT, created_at TEXT, UNIQUE(doc_id, version));
chapters(id TEXT PK, doc_id TEXT REF, idx INTEGER, title TEXT,
  page_start INTEGER, page_end INTEGER);
chunks(
  id TEXT PK, doc_id TEXT REF, version INTEGER, chapter_id TEXT,
  section TEXT, page_start INTEGER, page_end INTEGER,
  chunk_type TEXT,                                -- text|table|formula|figure|heading
  char_start INTEGER, char_end INTEGER, token_count INTEGER,
  content_hash TEXT, parser_version TEXT, chunking_version TEXT,
  ordinal INTEGER, content TEXT NOT NULL
);
chunks_fts USING fts5(chunk_id UNINDEXED, doc_id UNINDEXED, title, content,
  tokenize='unicode61 remove_diacritics 2');
document_assets(id TEXT PK, doc_id TEXT REF, sha256 TEXT, path TEXT, page INTEGER,
  kind TEXT, width INTEGER, height INTEGER, ocr_text TEXT,
  vision_description TEXT, vision_model TEXT, created_at TEXT);
summaries(id TEXT PK, doc_id TEXT REF, kind TEXT, chapter_id TEXT, content TEXT,
  model TEXT, sources_json TEXT, created_at TEXT);
glossary(id TEXT PK, doc_id TEXT REF, term TEXT, definition TEXT, sources_json TEXT);
ingestion_events(id INTEGER PK AUTOINCREMENT, job_id TEXT, doc_id TEXT,
  stage TEXT, level TEXT, message TEXT, data_json TEXT, created_at TEXT);
```

## 2. Cola y checkpoints
```sql
jobs(id TEXT PK, type TEXT NOT NULL, status TEXT NOT NULL, priority INTEGER DEFAULT 100,
  doc_id TEXT, payload_json TEXT NOT NULL DEFAULT '{}',
  attempts INTEGER DEFAULT 0, max_attempts INTEGER DEFAULT 5,
  lease_owner TEXT, lease_expires_at TEXT, heartbeat_at TEXT,
  cancel_requested INTEGER DEFAULT 0, error TEXT, result_json TEXT,
  created_at TEXT, started_at TEXT, finished_at TEXT);
job_stages(id TEXT PK, job_id TEXT REF, stage TEXT NOT NULL, status TEXT NOT NULL,
  attempt INTEGER DEFAULT 0, started_at TEXT, finished_at TEXT, duration_ms INTEGER,
  checkpoint_json TEXT, error TEXT, version TEXT, UNIQUE(job_id, stage));
dead_letters(id TEXT PK, job_id TEXT, doc_id TEXT, error TEXT, payload_json TEXT,
  created_at TEXT, resolved_at TEXT);
outbox(id INTEGER PK AUTOINCREMENT, op TEXT, collection TEXT, point_id TEXT,
  payload_json TEXT, status TEXT DEFAULT 'pending', attempts INTEGER DEFAULT 0,
  last_error TEXT, created_at TEXT, processed_at TEXT);
index_versions(id TEXT PK, kind TEXT, version TEXT, collection TEXT, dim INTEGER,
  model TEXT, status TEXT, created_at TEXT, activated_at TEXT);
```
## 3. Grafo
```sql
entities(id TEXT PK, name TEXT NOT NULL, canonical_name TEXT NOT NULL, type TEXT NOT NULL,
  description TEXT, confidence REAL, mention_count INTEGER DEFAULT 0,
  created_at TEXT, updated_at TEXT);
entity_aliases(id TEXT PK, entity_id TEXT REF, alias TEXT, source TEXT,
  UNIQUE(entity_id, alias));
entity_mentions(id TEXT PK, entity_id TEXT REF, doc_id TEXT REF, chunk_id TEXT REF,
  page INTEGER, excerpt TEXT, confidence REAL, extractor_model TEXT, extracted_at TEXT);
relations(id TEXT PK, source_entity_id TEXT REF, target_entity_id TEXT REF,
  relation_type TEXT NOT NULL, description TEXT, confidence REAL,
  doc_id TEXT REF, chunk_id TEXT REF, page INTEGER, excerpt TEXT,
  extractor_model TEXT, extracted_at TEXT,
  UNIQUE(source_entity_id, target_entity_id, relation_type, doc_id, chunk_id));
claims(id TEXT PK, doc_id TEXT REF, chunk_id TEXT REF, page INTEGER, text TEXT,
  stance TEXT, confidence REAL, extractor_model TEXT, extracted_at TEXT,
  subject_entity_id TEXT REF);
entity_merges(id TEXT PK, kept_entity_id TEXT, merged_entity_id TEXT, similarity REAL,
  rationale TEXT, created_at TEXT, reverted_at TEXT);
crosslinks(id TEXT PK, doc_a TEXT, doc_b TEXT, chunk_a TEXT, chunk_b TEXT,
  similarity REAL, method TEXT, created_at TEXT, UNIQUE(chunk_a, chunk_b));
insights(id TEXT PK, kind TEXT, doc_a TEXT, doc_b TEXT, claim_a TEXT, claim_b TEXT,
  classification TEXT, explanation TEXT, confidence REAL, limitations TEXT,
  evidence_a_json TEXT, evidence_b_json TEXT, model TEXT, created_at TEXT);
communities(id TEXT PK, level INTEGER, label TEXT, summary TEXT, size INTEGER,
  algorithm TEXT, computed_at TEXT);
community_members(community_id TEXT REF, entity_id TEXT REF, UNIQUE(community_id, entity_id));
master_topics(id TEXT PK, name TEXT, parent_id TEXT, description TEXT, doc_count INTEGER);
document_topics(doc_id TEXT REF, topic_id TEXT REF, weight REAL, UNIQUE(doc_id, topic_id));
```

## 4. Chat, evaluación, sistema
```sql
conversations(id TEXT PK, title TEXT, mode TEXT, scope_json TEXT, created_at TEXT, updated_at TEXT);
messages(id TEXT PK, conversation_id TEXT REF, role TEXT, content TEXT, mode TEXT,
  citations_json TEXT, meta_json TEXT, created_at TEXT);
citations(id TEXT PK, message_id TEXT REF, citation_id TEXT, doc_id TEXT, chunk_id TEXT,
  chapter TEXT, page_start INTEGER, page_end INTEGER, excerpt TEXT, score REAL, valid INTEGER);
evaluations(id TEXT PK, name TEXT, dataset_json TEXT, config_json TEXT, metrics_json TEXT,
  status TEXT, created_at TEXT, finished_at TEXT, repeatable INTEGER DEFAULT 1);
eval_results(id TEXT PK, evaluation_id TEXT REF, query TEXT, expected_json TEXT,
  retrieved_json TEXT, metrics_json TEXT, answer TEXT, citations_json TEXT, created_at TEXT);
settings(key TEXT PK, value_json TEXT, updated_at TEXT);
audit_log(id INTEGER PK AUTOINCREMENT, actor TEXT, action TEXT, target TEXT,
  details_json TEXT, ip TEXT, created_at TEXT);
model_registry(id TEXT PK, role TEXT, model TEXT, dim INTEGER, available INTEGER,
  last_checked TEXT, meta_json TEXT, UNIQUE(role, model));
```

## 5. Invariantes
- `documents.sha256` único: deduplicación por contenido.
- `chunks.id = 'chk_' + sha256(doc_id|ordinal|content_hash)[:24]` → determinista.
- `chunks_fts.chunk_id` siempre corresponde a `chunks.id`; se sincroniza en la misma transacción.
- Toda `entity_mention/relation/claim` referencia un `chunk_id` existente y conserva excerpt.
- `citations.chunk_id` debe existir y su `excerpt` debe ser subcadena de `chunks.content`.
- `jobs.status ∈ {queued,running,completed,failed,cancelled,dead}`.
- `job_stages` único por (job, stage) → checkpoints idempotentes.
- `outbox.status ∈ {pending,processing,done,failed}`; reintentable sin duplicar puntos (`point_id` determinista).

---

## 9. TABLAS AÑADIDAS EN HARDENING (ADITIVAS)

### 9.1 `admin_sessions`
| Columna | Tipo | Notas |
|---|---|---|
| id | TEXT PK | `ses_<hex>` |
| token_hash | TEXT UNIQUE | SHA-256 del token de sesión |
| csrf_hash | TEXT | SHA-256 del token CSRF |
| created_at / last_seen_at / expires_at | TEXT ISO-8601 | expiración y actividad |
| revoked_at | TEXT NULL | revocación lógica |
| ip / user_agent | TEXT | contexto acotado |

Índices: `idx_admin_sessions_expires`, `idx_admin_sessions_revoked`.
Nunca se persisten tokens en claro.

### 9.2 `metric_samples`
| Columna | Tipo | Notas |
|---|---|---|
| id | INTEGER PK | autoincremental |
| captured_at | TEXT | ISO-8601 |
| metrics_json | TEXT | agregados, sin contenido documental |

Índice: `idx_metric_samples_time`. Retención: 5000 filas.

### 9.3 Cambios en datos existentes
- `citations` (payload API) incluye `chunk_hash`; no cambia el esquema SQLite.
- `documents`/`chunks` no se alteran.
- Migraciones 003 y 004 son idempotentes y con checksum.
