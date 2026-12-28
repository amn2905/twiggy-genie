"""HTTP middleware for request IDs, security headers, body-size limits, and distributed rate limiting."""

from __future__ import annotations

import logging
import re
import time
import uuid

import anyio
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import Settings
from app.core.logging import request_id_ctx, scrub_text
from app.core.rate_limit import DistributedRateLimiter

logger = logging.getLogger(__name__)
_SAFE_REQ_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_INVITE_OR_JOIN_RE = re.compile(r"^/api/groups/[^/]+/(invite|invite-preview|join)$")


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "").strip()
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _rate_limit_rule(method: str, path: str) -> tuple[str, int] | None:
    if path in {"/health", "/api/health/database", "/openapi.json", "/docs", "/redoc"} or method == "OPTIONS":
        return None
    if method == "POST" and path == "/api/auth/login":
        return ("auth_login", 15)
    if method == "POST" and path == "/api/auth/register":
        return ("auth_register", 15)
    if method == "POST" and path == "/api/auth/google":
        return ("auth_google", 15)
    if method == "POST" and path == "/api/eval/token":
        return ("eval_token", 30)
    if method == "POST" and _INVITE_OR_JOIN_RE.match(path):
        return ("group_invite", 25)
    if method == "POST" and path.startswith("/api/checkout/"):
        return ("checkout", 40)
    if path.startswith("/api/"):
        return ("api_general", 300)
    return None


def _apply_security_headers(response: Response, *, path: str, is_prod: bool) -> None:
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    if is_prod:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if path.startswith(("/api/auth", "/api/profile", "/api/eval")):
        response.headers.setdefault("Cache-Control", "no-store")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Assigns correlation ID, enforces body limits/rate limits, and sets security headers."""

    def __init__(self, app, *, settings: Settings | None = None, rate_limiter: DistributedRateLimiter | None = None):
        super().__init__(app)
        self._settings = settings
        self._limiter = rate_limiter

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming = request.headers.get("X-Request-ID", "").strip()
        req_id = incoming if incoming and _SAFE_REQ_ID_RE.match(incoming) else str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        started = time.perf_counter()
        path = request.url.path
        is_prod = bool(self._settings and self._settings.app_env.strip().lower() == "production")

        try:
            # 1. Request body size limit (fail fast before buffering large payloads).
            if self._settings is not None:
                cl = request.headers.get("content-length")
                if cl and cl.isdigit() and int(cl) > self._settings.max_request_body_bytes:
                    resp = JSONResponse(
                        status_code=413,
                        content={
                            "error": {
                                "code": "PAYLOAD_TOO_LARGE",
                                "message": "Request body exceeds the maximum permitted size.",
                                "request_id": req_id,
                            }
                        },
                    )
                    resp.headers["X-Request-ID"] = req_id
                    _apply_security_headers(resp, path=path, is_prod=is_prod)
                    return resp

            # 2. Distributed Redis-backed rate limiting.
            if self._settings is not None and self._settings.rate_limit_enabled and self._limiter is not None:
                rule = _rate_limit_rule(request.method.upper(), path)
                if rule is not None:
                    bucket, limit = rule
                    auth_hdr = request.headers.get("authorization", "")
                    ident = f"{_client_ip(request)}:{auth_hdr[:24]}" if auth_hdr else _client_ip(request)
                    rl = await anyio.to_thread.run_sync(
                        lambda: self._limiter.check(
                            bucket=bucket,
                            identifier=ident,
                            limit=limit,
                            window_seconds=60,
                        )
                    )
                    if not rl.allowed:
                        resp = JSONResponse(
                            status_code=429,
                            content={
                                "error": {
                                    "code": "RATE_LIMITED",
                                    "message": "Too many requests. Please wait before retrying.",
                                    "request_id": req_id,
                                }
                            },
                            headers={"Retry-After": str(rl.retry_after_seconds)},
                        )
                        resp.headers["X-Request-ID"] = req_id
                        _apply_security_headers(resp, path=path, is_prod=is_prod)
                        return resp

            response = await call_next(request)
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            request_id_ctx.reset(token)

        response.headers["X-Request-ID"] = req_id
        _apply_security_headers(response, path=path, is_prod=is_prod)
        logger.info(
            "http_request",
            extra={
                "extra_fields": {
                    "request_id": req_id,
                    "method": request.method,
                    "path": scrub_text(path),
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                }
            },
        )
        return response
