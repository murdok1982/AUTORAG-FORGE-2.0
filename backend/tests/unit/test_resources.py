from __future__ import annotations

from pathlib import Path

from app.resources.manager import ResourceManager


def test_snapshot_contract(tmp_path: Path) -> None:
    manager = ResourceManager(tmp_path, "BALANCED")
    snapshot = manager.snapshot()
    data = snapshot.as_dict()
    assert data["ram_total_mb"] > 0
    assert data["ram_available_mb"] >= 0
    assert data["cpu_count"] >= 1
    assert data["disk_total_gb"] > 0
    assert data["vram_detectable"] is False
    assert data["vram_mb"] is None
    assert data["profile"] == "BALANCED"
    expected = data["ram_available_mb"] > 1024 and data["disk_free_gb"] > 1.0
    assert manager.can_accept_work() is bool(expected)


def test_profiles_limits(tmp_path: Path) -> None:
    manager = ResourceManager(tmp_path, "ECO")
    assert manager.apply_profile("ECO").embedding_batch == 4
    assert manager.apply_profile("PERFORMANCE").embedding_batch == 32
    assert manager.apply_profile("PERFORMANCE").max_jobs == 2
    assert manager.apply_profile("MANUAL").profile == "MANUAL"
    assert manager.apply_profile("BALANCED").num_ctx == 4096


def test_backpressure_on_low_memory(tmp_path: Path, monkeypatch) -> None:
    import app.resources.manager as module

    monkeypatch.setattr(module, "_meminfo", lambda: (16000, 500))
    manager = ResourceManager(tmp_path, "BALANCED")
    assert manager.can_accept_work() is False
    assert "RAM" in (manager.backpressure_reason() or "")
