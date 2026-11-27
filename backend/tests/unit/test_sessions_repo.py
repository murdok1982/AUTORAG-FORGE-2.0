from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.db.connection import Database
from app.db.migrate import migrate
from app.db.repositories.sessions import SessionRepository


def _repo(tmp_path: Path) -> SessionRepository:
    db = Database(tmp_path / "app.db")
    migrate(db)
    return SessionRepository(db)


def test_session_lifecycle_and_hash_storage(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    created = repo.create(ttl_minutes=10, ip="127.0.0.1", user_agent="pytest")
    row = repo.find_valid(created["token"])
    assert row is not None
    assert row["id"] == created["id"]
    # Nunca se guarda el token en claro.
    stored = repo.db.query_one("SELECT * FROM admin_sessions")
    assert created["token"] not in str(stored)
    assert created["csrf_token"] not in str(stored)
    assert repo.find_valid("token-falso") is None
    assert repo.find_valid("") is None
    assert repo.verify_csrf(row, created["csrf_token"]) is True
    assert repo.verify_csrf(row, "otro") is False
    assert repo.verify_csrf(row, "") is False


def test_rotation_revokes_previous_session(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    first = repo.create(ttl_minutes=10)
    row = repo.find_valid(first["token"])
    assert row is not None
    second = repo.rotate(row, ttl_minutes=10)
    assert repo.find_valid(first["token"]) is None
    assert repo.find_valid(second["token"]) is not None
    assert second["csrf_token"] != first["csrf_token"]


def test_revoke_all_keeps_current_and_purge(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    first = repo.create(ttl_minutes=10)
    second = repo.create(ttl_minutes=10)
    assert repo.stats()["active"] == 2
    revoked = repo.revoke_all(keep_id=second["id"])
    assert revoked == 1
    assert repo.find_valid(first["token"]) is None
    assert repo.find_valid(second["token"]) is not None
    assert len(repo.list_active()) == 1
    assert repo.purge_expired() >= 1
    assert repo.stats()["active"] == 1
    assert repo.revoke_token(second["token"]) is True
    assert repo.revoke_token("inexistente") is False


def test_expired_session_is_not_valid(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    created = repo.create(ttl_minutes=10)
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    repo.db.execute(
        "UPDATE admin_sessions SET expires_at=? WHERE id=?",
        (past, created["id"]),
    )
    assert repo.find_valid(created["token"]) is None
