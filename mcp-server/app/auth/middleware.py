"""Pure ASGI middleware enforcing Bearer auth on /mcp and propagating request IDs."""

from __future__ import annotations

import logging
import re
import time
import uuid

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

        async def send_with_request_id(message) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = int(message.get("status", 500))
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", req_id.encode("latin-1")))
                message["headers"] = headers
            await send(message)

        principal_ctx_token = None
        try:
            # Public liveness/readiness and CORS preflight skip bearer verification.
            is_mcp_path = path == "/mcp" or path.startswith("/mcp/")
            if is_mcp_path and method != "OPTIONS":
                auth_header = _extract_header(scope, b"authorization")
                raw_token = _parse_bearer_token(auth_header)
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
