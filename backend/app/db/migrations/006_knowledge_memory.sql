-- Memoria de conocimiento con procedencia obligatoria y caducidad.
-- Aditivo: no modifica tablas existentes.
CREATE TABLE IF NOT EXISTS knowledge_memory (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    content TEXT NOT NULL,
    provenance_json TEXT NOT NULL,
    doc_id TEXT,
    chunk_id TEXT,
    query_hash TEXT,
    confidence REAL NOT NULL DEFAULT 0.0,
    ttl_at TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    uses INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    last_used_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_memory_kind_status ON knowledge_memory(kind, status);
CREATE INDEX IF NOT EXISTS idx_memory_ttl ON knowledge_memory(ttl_at);
CREATE INDEX IF NOT EXISTS idx_memory_query ON knowledge_memory(query_hash);

CREATE TABLE IF NOT EXISTS memory_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    memory_id TEXT NOT NULL,
    action TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY(memory_id) REFERENCES knowledge_memory(id)
);
CREATE INDEX IF NOT EXISTS idx_memory_events_memory ON memory_events(memory_id, id DESC);
