-- Integridad y procedencia persistida de citas.
-- Permite revalidar una cita histórica sin depender de la respuesta original.

ALTER TABLE citations ADD COLUMN chunk_hash TEXT;
ALTER TABLE citations ADD COLUMN doc_sha256 TEXT;
ALTER TABLE citations ADD COLUMN doc_version INTEGER;
ALTER TABLE citations ADD COLUMN source TEXT;
ALTER TABLE citations ADD COLUMN verification_json TEXT;
