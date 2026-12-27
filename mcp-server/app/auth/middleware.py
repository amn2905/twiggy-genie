"""Pure ASGI middleware enforcing Bearer auth on /mcp and propagating request IDs."""

from __future__ import annotations

import hashlib
import logging
import math
import re
import threading
import time
import uuid

import anyio
import httpx
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.auth.token_resolver import (
    TokenAuthError,
    reset_current_principal,
    resolve_bearer_token,
    set_current_principal,
)
from app.config import Settings
from app.logging.setup import request_id_ctx, scrub_text

logger = logging.getLogger(__name__)
_SAFE_REQ_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_LUA_INCR_EXPIRE = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
  redis.call('PEXPIRE', KEYS[1], ARGV[1])
end
local pttl = redis.call('PTTL', KEYS[1])
return {current, pttl}
"""


def _extract_header(scope: Scope, target: bytes) -> str:
    for key, val in scope.get("headers", ()):
        if key.lower() == target:
            return val.decode("latin-1").strip()
    return ""


def _parse_bearer_token(auth_header: str) -> str:
    if not auth_header:
        return ""
    parts = auth_header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return ""
    return parts[1].strip()


class McpAuthAndRequestMiddleware:
    """Enforces per-request Bearer-token validation on /mcp without buffering SSE streams."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        settings: Settings,
        http_client: httpx.AsyncClient,
    ) -> None:
        self.app = app
        self.settings = settings
        self.http_client = http_client
        self._redis = None
        self._redis_lock = threading.Lock()
        self._mem_lock = threading.Lock()
        self._mem_buckets: dict[str, tuple[int, float]] = {}

    def _check_rate_limit(self, identifier: str) -> tuple[bool, int]:
        limit = self.settings.rate_limit_per_minute
        safe_id = hashlib.sha256(identifier.encode("utf-8")).hexdigest()[:20]
        key = f"twiggy:mcp:rl:{safe_id}"
        if self.settings.redis_url.strip():
            try:
                with self._redis_lock:
                    if self._redis is None:
                        import redis

                        self._redis = redis.Redis.from_url(
                            self.settings.redis_url.strip(),
                            socket_connect_timeout=0.5,
                            socket_timeout=0.5,
                            max_connections=self.settings.redis_max_connections,
                            health_check_interval=30,
                        )
                    cli = self._redis
                res = cli.eval(_LUA_INCR_EXPIRE, 1, key, 60_000)
                cnt, pttl = int(res[0]), max(1000, int(res[1]))
                return cnt <= limit, max(1, math.ceil(pttl / 1000))
            except Exception:
                pass
        now = time.monotonic()
        with self._mem_lock:
            cnt, exp = self._mem_buckets.get(key, (0, now + 60.0))
            if now >= exp:
                cnt, exp = 0, now + 60.0
            cnt += 1
            self._mem_buckets[key] = (cnt, exp)
            return cnt <= limit, max(1, math.ceil(exp - now))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "").upper()

        incoming_req_id = _extract_header(scope, b"x-request-id")
        req_id = incoming_req_id if incoming_req_id and _SAFE_REQ_ID_RE.match(incoming_req_id) else str(uuid.uuid4())
        req_ctx_token = request_id_ctx.set(req_id)
        started = time.perf_counter()
        status_holder = {"status": 500}

        is_prod = self.settings.app_env.strip().lower() == "production"

        async def send_with_request_id(message) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = int(message.get("status", 500))
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", req_id.encode("latin-1")))
                headers.append((b"x-content-type-options", b"nosniff"))
                headers.append((b"x-frame-options", b"DENY"))
                headers.append((b"referrer-policy", b"no-referrer"))
                if is_prod:
                    headers.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
                message["headers"] = headers
            await send(message)

        principal_ctx_token = None
        try:
            # Fail fast on oversized request bodies.
            cl = _extract_header(scope, b"content-length")
            if cl.isdigit() and int(cl) > self.settings.max_request_body_bytes:
                resp = JSONResponse(
                    status_code=413,
                    content={"error": {"code": "PAYLOAD_TOO_LARGE", "message": "Request body too large.", "request_id": req_id}},
                )
                await resp(scope, receive, send_with_request_id)
                return

            # Public liveness/readiness and CORS preflight skip bearer verification.
            is_mcp_path = path == "/mcp" or path.startswith("/mcp/")
            if is_mcp_path and method != "OPTIONS":
                auth_header = _extract_header(scope, b"authorization")
                raw_token = _parse_bearer_token(auth_header)
                client_host = (scope.get("client") or ("unknown", 0))[0]
                allowed, retry_after = await anyio.to_thread.run_sync(
                    self._check_rate_limit, raw_token or str(client_host)
                )
                if not allowed:
                    resp = JSONResponse(
                        status_code=429,
                        content={"error": {"code": "RATE_LIMITED", "message": "Too many MCP requests.", "request_id": req_id}},
                        headers={"Retry-After": str(retry_after)},
                    )
                    await resp(scope, receive, send_with_request_id)
                    return
                if not raw_token:
                    code = "INVALID_TOKEN" if auth_header else "AUTHENTICATION_REQUIRED"
                    msg = (
                        "Authorization header must use the 'Bearer <token>' scheme."
                        if auth_header
                        else "Authorization header with Bearer token is required."
                    )
                    resp = JSONResponse(
                        status_code=401,
                        content={"error": {"code": code, "message": msg, "request_id": req_id}},
                        headers={"WWW-Authenticate": 'Bearer realm="twiggy-mcp"'},
                    )
                    await resp(scope, receive, send_with_request_id)
                    return

                try:
                    principal = await resolve_bearer_token(raw_token, self.settings, self.http_client)
                except TokenAuthError as exc:
                    headers = {"WWW-Authenticate": 'Bearer realm="twiggy-mcp"'} if exc.status_code == 401 else None
                    resp = JSONResponse(
                        status_code=exc.status_code,
                        content={
                            "error": {
                                "code": exc.code,
                                "message": exc.message,
                                "request_id": req_id,
                            }
                        },
                        headers=headers,
                    )
                    await resp(scope, receive, send_with_request_id)
                    return

                principal_ctx_token = set_current_principal(principal)

            await self.app(scope, receive, send_with_request_id)
        finally:
            if principal_ctx_token is not None:
                reset_current_principal(principal_ctx_token)
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.info(
                "mcp_http_request",
                extra={
                    "extra_fields": {
                        "method": method,
                        "path": scrub_text(path),
                        "status_code": status_holder["status"],
                        "duration_ms": duration_ms,
                    }
                },
            )
            request_id_ctx.reset(req_ctx_token)
