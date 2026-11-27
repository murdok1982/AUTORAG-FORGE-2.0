from __future__ import annotations

from app.security.rate_limit import SlidingWindowLimiter


def test_buckets_are_bounded_and_oldest_is_evicted() -> None:
    limiter = SlidingWindowLimiter(per_minute=1000, max_keys=10)
    for index in range(500):
        allowed, _retry = limiter.allow(f"client-{index}:read", 100)
        assert allowed
    metrics = limiter.metrics()
    assert metrics["buckets"] <= 10
    assert metrics["max_keys"] == 10
    assert metrics["evictions"] >= 490
    assert metrics["allowed"] == 500


def test_limits_are_enforced_per_key() -> None:
    limiter = SlidingWindowLimiter(per_minute=3, max_keys=100)
    results = [limiter.allow("ip:chat", 3)[0] for _ in range(5)]
    assert results == [True, True, True, False, False]
    metrics = limiter.metrics()
    assert metrics["rejected"] == 2
    assert metrics["buckets"] == 1


def test_sweep_removes_expired_buckets(monkeypatch) -> None:
    limiter = SlidingWindowLimiter(per_minute=10, max_keys=100)
    for index in range(20):
        limiter.allow(f"k{index}", 10)
    # Envejece artificialmente todos los buckets más allá de la ventana.
    for bucket in limiter._hits.values():
        bucket.clear()
    limiter.allow("nuevo", 10)
    limiter._calls = 255
    limiter.allow("otro", 10)
    assert len(limiter._hits) == 2
    assert limiter.metrics()["sweeps"] >= 1


def test_reset_clears_state_and_metrics() -> None:
    limiter = SlidingWindowLimiter(per_minute=1)
    limiter.allow("a", 1)
    limiter.allow("a", 1)
    limiter.reset()
    assert limiter.metrics() == {
        "buckets": 0,
        "max_keys": 10000,
        "per_minute": 1,
        "allowed": 0,
        "rejected": 0,
        "evictions": 0,
        "sweeps": 0,
        "calls": 0,
    }
