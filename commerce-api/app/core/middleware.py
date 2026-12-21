"""HTTP middleware for request correlation IDs and structured access logging."""

from __future__ import annotations

import logging
import re
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging import request_id_ctx, scrub_text

logger = logging.getLogger(__name__)
_SAFE_REQ_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Assigns a safe correlation ID to every request and logs latency/status."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming = request.headers.get("X-Request-ID", "").strip()
        req_id = incoming if incoming and _SAFE_REQ_ID_RE.match(incoming) else str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            request_id_ctx.reset(token)

        response.headers["X-Request-ID"] = req_id
        logger.info(
            "http_request",
            extra={
                "extra_fields": {
                    "request_id": req_id,
                    "method": request.method,
                    "path": scrub_text(request.url.path),
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                }
            },
        )
        return response
