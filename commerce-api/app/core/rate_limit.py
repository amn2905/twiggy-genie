"""Distributed Redis-backed fixed-window rate limiter with safe non-prod memory fallback."""

from __future__ import annotations

import hashlib
import logging
import math
import threading
import time
from dataclasses import dataclass

logger = logging.getLogger(__name__)

_LUA_INCR_EXPIRE = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
  redis.call('PEXPIRE', KEYS[1], ARGV[1])
end
local pttl = redis.call('PTTL', KEYS[1])
return {current, pttl}
"""


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int
    backend: str


def hash_rate_key(raw: str) -> str:
    """Hash IP/token identifiers so raw secrets or emails are never stored in Redis keys."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


class DistributedRateLimiter:
    """Atomic Redis rate limiter supporting multi-instance deployments."""

    def __init__(
        self,
        redis_url: str = "",
        *,
        key_prefix: str = "twiggy:rl",
        max_connections: int = 50,
    ) -> None:
        self.redis_url = (redis_url or "").strip()
        self.key_prefix = key_prefix
        self.max_connections = max(5, int(max_connections))
        self._redis = None
        self._redis_lock = threading.Lock()
        self._mem_lock = threading.Lock()
        self._mem_buckets: dict[str, tuple[int, float]] = {}

    def _get_redis(self):
        if not self.redis_url:
            return None
        if self._redis is not None:
            return self._redis
        with self._redis_lock:
            if self._redis is None:
                import redis  # Lazy import so unit tests without redis package still import safely

                self._redis = redis.Redis.from_url(
                    self.redis_url,
                    socket_connect_timeout=0.5,
                    socket_timeout=0.5,
                    max_connections=self.max_connections,
                    health_check_interval=30,
                    decode_responses=False,
                )
        return self._redis

    def check(
        self,
        *,
        bucket: str,
        identifier: str,
        limit: int,
        window_seconds: int = 60,
    ) -> RateLimitResult:
        safe_id = hash_rate_key(identifier or "anon")
        window_ms = max(1000, window_seconds * 1000)
        key = f"{self.key_prefix}:{bucket}:{safe_id}"

        client = self._get_redis()
        if client is not None:
            try:
                res = client.eval(_LUA_INCR_EXPIRE, 1, key, window_ms)
                count = int(res[0])
                pttl_ms = max(1000, int(res[1]))
                retry_after = max(1, math.ceil(pttl_ms / 1000))
                allowed = count <= limit
                return RateLimitResult(
                    allowed=allowed,
                    limit=limit,
                    remaining=max(0, limit - count),
                    retry_after_seconds=retry_after if not allowed else 0,
                    backend="redis",
                )
            except Exception as exc:
                logger.warning(
                    "rate_limiter_redis_fallback",
                    extra={"extra_fields": {"error_type": type(exc).__name__, "bucket": bucket}},
                )

        # In-process fallback (dev/qa/unit only; production validator requires REDIS_URL).
        now = time.monotonic()
        with self._mem_lock:
            if len(self._mem_buckets) > 10_000:
                self._mem_buckets = {k: v for k, v in self._mem_buckets.items() if v[1] > now}
            count, expires_at = self._mem_buckets.get(key, (0, now + window_seconds))
            if now >= expires_at:
                count = 0
                expires_at = now + window_seconds
            count += 1
            self._mem_buckets[key] = (count, expires_at)
            retry_after = max(1, math.ceil(expires_at - now))
            allowed = count <= limit
            return RateLimitResult(
                allowed=allowed,
                limit=limit,
                remaining=max(0, limit - count),
                retry_after_seconds=retry_after if not allowed else 0,
                backend="memory",
            )
