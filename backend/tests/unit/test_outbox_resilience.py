"""Outbox: idempotencia, leases, backoff exponencial y dead-letter queue."""

from __future__ import annotations

from pathlib import Path

from app.db.connection import Database
from app.db.migrate import migrate
from app.db.repositories.indexing import OutboxRepository


def repository(tmp_path: Path) -> tuple[OutboxRepository, Database]:
    db = Database(tmp_path / "app.db")
    migrate(db)
    return OutboxRepository(db), db


def test_enqueue_is_idempotent_by_key(tmp_path: Path) -> None:
    outbox, db = repository(tmp_path)
    first = outbox.enqueue(
        "upsert",
        "col",
        "chk_1",
        {"vector": [0.1]},
        idempotency_key="upsert:col:chk_1:1",
    )
    second = outbox.enqueue(
        "upsert",
        "col",
        "chk_1",
        {"vector": [0.2]},
        idempotency_key="upsert:col:chk_1:1",
    )
    assert first == second
    assert db.scalar("SELECT COUNT(*) FROM outbox") == 1


def test_claim_uses_lease_and_blocks_second_owner(tmp_path: Path) -> None:
    outbox, _ = repository(tmp_path)
    outbox.enqueue("upsert", "col", "chk_1", {"vector": [0.1]})
    claimed = outbox.claim(owner="worker-a", lease_seconds=60)
    assert len(claimed) == 1
    assert claimed[0]["status"] == "processing"
    assert claimed[0]["lease_owner"] == "worker-a"
    assert outbox.claim(owner="worker-b", lease_seconds=60) == []


def test_mark_done_releases_lease_and_clears_pending(tmp_path: Path) -> None:
    outbox, _ = repository(tmp_path)
    outbox.enqueue("upsert", "col", "chk_1", {"vector": [0.1]})
    item = outbox.claim(owner="worker-a", lease_seconds=60)[0]
    outbox.mark_done(item["id"], owner="worker-a")
    stats = outbox.stats()
    assert stats["done"] == 1
    assert stats["pending_total"] == 0


def test_failure_uses_backoff_and_moves_to_dlq(tmp_path: Path) -> None:
    outbox, _ = repository(tmp_path)
    outbox.enqueue("upsert", "col", "chk_1", {"vector": [0.1]}, max_attempts=2)
    first = outbox.claim(owner="worker-a", lease_seconds=60)[0]
    outbox.mark_failed(first["id"], "fallo simulado", owner="worker-a", base_seconds=30)
    row = outbox.db.query_one("SELECT * FROM outbox WHERE id=?", (first["id"],))
    assert row is not None
    assert row["status"] == "failed"
    assert row["next_retry_at"] >= row["updated_at"]
    # El backoff impide reclamarla inmediatamente.
    assert outbox.claim(owner="worker-a", lease_seconds=60) == []
    # Segundo fallo alcanza max_attempts y va a DLQ.
    outbox.db.execute(
        "UPDATE outbox SET next_retry_at='2000-01-01T00:00:00+00:00' WHERE id=?",
        (first["id"],),
    )
    second = outbox.claim(owner="worker-a", lease_seconds=60)[0]
    outbox.mark_failed(second["id"], "fallo definitivo", owner="worker-a")
    stats = outbox.stats()
    assert stats["dead_letters"] == 1
    assert outbox.claim(owner="worker-a", lease_seconds=60) == []
    assert outbox.requeue_dead() == 1
    assert outbox.stats()["pending"] == 1


def test_expired_lease_is_recovered(tmp_path: Path) -> None:
    outbox, db = repository(tmp_path)
    outbox.enqueue("upsert", "col", "chk_1", {"vector": [0.1]}, max_attempts=3)
    item = outbox.claim(owner="worker-a", lease_seconds=60)[0]
    db.execute(
        "UPDATE outbox SET lease_until='2000-01-01T00:00:00+00:00' WHERE id=?",
        (item["id"],),
    )
    assert outbox.release_expired_leases() == 1
    row = db.query_one("SELECT * FROM outbox WHERE id=?", (item["id"],))
    assert row is not None
    assert row["status"] == "failed"
    assert row["attempts"] == 1
    assert row["lease_owner"] is None


def test_claim_orders_by_document_and_generation(tmp_path: Path) -> None:
    outbox, _ = repository(tmp_path)
    outbox.enqueue("upsert", "col", "b", {"vector": [0.1]}, doc_id="doc_b", generation=1)
    outbox.enqueue("upsert", "col", "a2", {"vector": [0.1]}, doc_id="doc_a", generation=2)
    outbox.enqueue("upsert", "col", "a1", {"vector": [0.1]}, doc_id="doc_a", generation=1)
    claimed = outbox.claim(owner="worker-a", lease_seconds=60)
    assert [item["point_id"] for item in claimed] == ["a1", "a2", "b"]
