-- Generaciones de chunks: activación atómica, historial y rollback.

ALTER TABLE documents ADD COLUMN chunk_generation INTEGER NOT NULL DEFAULT 1;

CREATE TABLE IF NOT EXISTS chunk_history (
    id TEXT NOT NULL,
    doc_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    chapter_id TEXT,
    section TEXT,
    page_start INTEGER,
    page_end INTEGER,
    chunk_type TEXT NOT NULL,
    char_start INTEGER NOT NULL,
    char_end INTEGER NOT NULL,
    token_count INTEGER NOT NULL,
    content_hash TEXT NOT NULL,
    parser_version TEXT NOT NULL,
    chunking_version TEXT NOT NULL,
    ordinal INTEGER NOT NULL,
    content TEXT NOT NULL,
    generation INTEGER NOT NULL,
    archived_at TEXT NOT NULL,
    PRIMARY KEY (id, generation)
);
CREATE INDEX IF NOT EXISTS idx_chunk_history_doc
    ON chunk_history(doc_id, generation);

CREATE TABLE IF NOT EXISTS chapter_history (
    id TEXT NOT NULL,
    doc_id TEXT NOT NULL,
    idx INTEGER NOT NULL,
    title TEXT NOT NULL,
    page_start INTEGER,
    page_end INTEGER,
    generation INTEGER NOT NULL,
    archived_at TEXT NOT NULL,
    PRIMARY KEY (id, generation)
);
CREATE INDEX IF NOT EXISTS idx_chapter_history_doc
    ON chapter_history(doc_id, generation);
