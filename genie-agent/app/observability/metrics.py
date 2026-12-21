"""Metrics, optional verified LLM cost calculation, and per-user rate/concurrency guard."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from dataclasses import dataclass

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


class UserRequestLimiter:
    """In-memory per-user sliding-window rate limit and concurrency semaphore."""

    def __init__(self, *, max_concurrent: int, max_per_minute: int) -> None:
        self.max_concurrent = max_concurrent
        self.max_per_minute = max_per_minute
        self._active: dict[str, int] = defaultdict(int)
        self._history: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    @asynccontextmanager
    async def acquire(self, user_id: str):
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
            if self._active[user_id] >= self.max_concurrent:
                raise RateLimitError(
                    "CONCURRENCY_LIMIT_EXCEEDED",
                    "Too many simultaneous Genie requests for this account.",
                )
            dq.append(now)
            self._active[user_id] += 1
        try:
            yield
        finally:
            async with self._lock:
                self._active[user_id] = max(0, self._active[user_id] - 1)
