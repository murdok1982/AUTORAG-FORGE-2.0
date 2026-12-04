-- Outbox transaccional recuperable: idempotencia, leases, backoff y DLQ.

ALTER TABLE outbox ADD COLUMN doc_id TEXT;
ALTER TABLE outbox ADD COLUMN generation INTEGER;
ALTER TABLE outbox ADD COLUMN idempotency_key TEXT;
ALTER TABLE outbox ADD COLUMN next_retry_at TEXT;
ALTER TABLE outbox ADD COLUMN max_attempts INTEGER NOT NULL DEFAULT 5;
ALTER TABLE outbox ADD COLUMN lease_owner TEXT;
ALTER TABLE outbox ADD COLUMN lease_until TEXT;
ALTER TABLE outbox ADD COLUMN updated_at TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS idx_outbox_idempotency
    ON outbox(idempotency_key)
    WHERE idempotency_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_outbox_retry
    ON outbox(status, next_retry_at, id);
CREATE INDEX IF NOT EXISTS idx_outbox_document
    ON outbox(doc_id, generation, id);
