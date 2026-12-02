-- Grafos temporales: intervalos de validez en relaciones y afirmaciones (aditivo).
ALTER TABLE relations ADD COLUMN valid_from TEXT;
ALTER TABLE relations ADD COLUMN valid_to TEXT;
ALTER TABLE claims ADD COLUMN valid_from TEXT;
ALTER TABLE claims ADD COLUMN valid_to TEXT;
CREATE INDEX IF NOT EXISTS idx_relations_valid ON relations(valid_from, valid_to);
CREATE INDEX IF NOT EXISTS idx_claims_valid ON claims(valid_from, valid_to);
