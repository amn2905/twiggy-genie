"""Regression tests for concurrency, pool timeouts, and non-blocking event-loop paths."""

from __future__ import annotations

import asyncio
import time
from unittest.mock import MagicMock

from app.core.config import Settings
from app.core.rate_limit import DistributedRateLimiter
from app.services.order_simulator import run_simulator_loop


def test_pool_and_redis_settings_defaults_and_overrides() -> None:
    cfg = Settings(
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        DB_POOL_TIMEOUT_SECONDS=7,
        REDIS_MAX_CONNECTIONS=32,
    )
    assert cfg.db_pool_timeout_seconds == 7
    assert cfg.redis_max_connections == 32


def test_rate_limiter_passes_pool_bounds() -> None:
    limiter = DistributedRateLimiter("", key_prefix="test:rl", max_connections=25)
    assert limiter.max_connections == 25
    res = limiter.check(bucket="api_general", identifier="198.51.100.1", limit=2, window_seconds=60)
    assert res.allowed is True
    assert res.backend == "memory"


def test_simulator_loop_does_not_block_event_loop(monkeypatch) -> None:
    """Slow/saturated synchronous DB ticks must run in a worker thread, keeping the loop responsive."""

    def slow_advance(_session, _settings):
        time.sleep(0.35)
        return []

    monkeypatch.setattr("app.services.order_simulator.advance_due_orders", slow_advance)

    fake_session = MagicMock()
    fake_factory = MagicMock(return_value=fake_session)
    cfg = Settings(
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        ORDER_SIM_POLL_SECONDS=10.0,
    )

    async def exercise() -> float:
        stop = asyncio.Event()
        task = asyncio.create_task(run_simulator_loop(fake_factory, cfg, stop))
        await asyncio.sleep(0.05)
        t0 = time.perf_counter()
        await asyncio.sleep(0.02)
        loop_delay_ms = (time.perf_counter() - t0) * 1000.0
        stop.set()
        await asyncio.wait_for(task, timeout=2.0)
        return loop_delay_ms

    delay_ms = asyncio.run(exercise())
    assert delay_ms < 150.0, f"Event loop blocked by simulator tick ({delay_ms:.1f} ms)"
    assert fake_session.close.called


def test_shielded_cancel_scope_releases_sse_slot() -> None:
    """Thread-offloaded cleanup inside a cancelled SSE task must still execute."""
    import anyio

    released: list[str] = []

    def _release(token: str) -> None:
        time.sleep(0.05)
        released.append(token)

    async def exercise() -> None:
        async with anyio.create_task_group() as tg:
            async def worker() -> None:
                try:
                    await anyio.sleep(10.0)
                finally:
                    with anyio.CancelScope(shield=True):
                        await anyio.to_thread.run_sync(_release, "sse_test_lease")

            tg.start_soon(worker)
            await asyncio.sleep(0.05)
            tg.cancel_scope.cancel()

    anyio.run(exercise)
    assert released == ["sse_test_lease"]
