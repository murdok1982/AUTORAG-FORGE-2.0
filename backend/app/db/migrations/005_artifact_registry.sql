-- Registro unificado de artefactos (modelos, parsers, chunking, índices, datasets).
-- Aditivo: no modifica tablas existentes.
CREATE TABLE IF NOT EXISTS artifact_registry (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    version TEXT NOT NULL,
    checksum TEXT NOT NULL,
    config_json TEXT NOT NULL DEFAULT '{}',
    dependencies_json TEXT NOT NULL DEFAULT '[]',
    compatibility_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'registered',
    provenance TEXT NOT NULL DEFAULT 'local',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(kind, name, version)
);
CREATE INDEX IF NOT EXISTS idx_artifact_registry_kind ON artifact_registry(kind, status);
CREATE INDEX IF NOT EXISTS idx_artifact_registry_name ON artifact_registry(name);

CREATE TABLE IF NOT EXISTS artifact_activations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    artifact_id TEXT NOT NULL,
    activated_at TEXT NOT NULL,
    reason TEXT,
    FOREIGN KEY(artifact_id) REFERENCES artifact_registry(id)
);
CREATE INDEX IF NOT EXISTS idx_artifact_activations_kind
    ON artifact_activations(kind, activated_at DESC);
