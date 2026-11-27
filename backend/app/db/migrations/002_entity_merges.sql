-- Fusión reversible de entidades
ALTER TABLE entities ADD COLUMN merged_into TEXT REFERENCES entities(id) ON DELETE SET NULL;
ALTER TABLE entity_merges ADD COLUMN affected_mentions_json TEXT NOT NULL DEFAULT '[]';
ALTER TABLE entity_merges ADD COLUMN affected_relations_json TEXT NOT NULL DEFAULT '[]';
CREATE INDEX IF NOT EXISTS idx_entities_merged ON entities(merged_into);
