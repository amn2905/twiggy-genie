"""Metrics, optional verified LLM cost calculation, and per-user rate/concurrency guard."""

from __future__ import annotations

import asyncio
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from dataclasses import dataclass

import anyio

from app.config import Settings


@dataclass(frozen=True)
class TurnMetrics:
    request_id: str
    conversation_id: str
    user_id: str
    provider: str
    model: str
    input_tokens: int | None
    output_tokens: int | None
    estimated_cost_usd: float | None
    tool_calls: int
    total_latency_ms: float


def estimate_cost_usd(
    settings: Settings,
    *,
    input_tokens: int | None,
    output_tokens: int | None,
) -> float | None:
    """Compute estimated USD cost ONLY when actual usage AND verified pricing exist."""
    if (
        input_tokens is None
        or output_tokens is None
        or settings.llm_input_cost_per_1m is None
        or settings.llm_output_cost_per_1m is None
    ):
        return None
    cost = (
        (input_tokens / 1_000_000.0) * settings.llm_input_cost_per_1m
        + (output_tokens / 1_000_000.0) * settings.llm_output_cost_per_1m
    )
    return round(cost, 8)


class RateLimitError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 429) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


_LUA_INCR_EXPIRE = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
  redis.call('PEXPIRE', KEYS[1], ARGV[1])
end
return current
"""


class UserRequestLimiter:
    """Per-user rate limiter (shared Redis when REDIS_URL is set) and concurrency guard."""

    def __init__(
        self,
        *,
        max_concurrent: int,
        max_per_minute: int,
        redis_url: str = "",
        max_connections: int = 50,
    ) -> None:
        self.max_concurrent = max_concurrent
        self.max_per_minute = max_per_minute
        self.redis_url = (redis_url or "").strip()
        self.max_connections = max(5, int(max_connections))
        self._redis = None
        self._redis_lock = threading.Lock()
        self._active: dict[str, int] = defaultdict(int)
        self._history: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    def _redis_allow(self, user_id: str) -> bool | None:
        if not self.redis_url:
            return None
        try:
            with self._redis_lock:
                if self._redis is None:
                    import redis

                    self._redis = redis.Redis.from_url(
                        self.redis_url,
                        socket_connect_timeout=0.5,
                        socket_timeout=0.5,
                        max_connections=self.max_connections,
                        health_check_interval=30,
                    )
                cli = self._redis
            key = f"twiggy:genie:rl:{user_id}"
            count = int(cli.eval(_LUA_INCR_EXPIRE, 1, key, 60_000))
            return count <= self.max_per_minute
        except Exception:
            return None

    @asynccontextmanager
    async def acquire(self, user_id: str):
        async with self._lock:
            if self._active[user_id] >= self.max_concurrent:
                raise RateLimitError(
                    "CONCURRENCY_LIMIT_EXCEEDED",
                    "Too many simultaneous Genie requests for this account.",
                )
            self._active[user_id] += 1

        admitted = False
        try:
            # Perform synchronous Redis check off the event loop and outside `self._lock`.
            redis_ok = await anyio.to_thread.run_sync(self._redis_allow, user_id)
            if redis_ok is False:
                raise RateLimitError(
                    "RATE_LIMIT_EXCEEDED",
                    "Too many requests. Please wait a moment and try again.",
                )
            if redis_ok is None:
                now = time.monotonic()
                async with self._lock:
                    dq = self._history[user_id]
                    cutoff = now - 60.0
                    while dq and dq[0] < cutoff:
                        dq.popleft()
                    if len(dq) >= self.max_per_minute:
                        raise RateLimitError(
                            "RATE_LIMIT_EXCEEDED",
                            "Too many requests. Please wait a moment and try again.",
                        )
                    dq.append(now)
            admitted = True
            yield
        finally:
            async with self._lock:
                self._active[user_id] = max(0, self._active[user_id] - 1)
                if not admitted and self._active[user_id] == 0:
                    self._active.pop(user_id, None)
