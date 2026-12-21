"""Server-Sent Events formatting helper with safe JSON serialization."""

from __future__ import annotations

import json
from typing import Any

from app.observability.logging import scrub_text


def format_sse(event: str, data: dict[str, Any]) -> str:
    """Serialize `(event, data)` into standard SSE wire framing."""
    encoded = json.dumps(data, default=str, ensure_ascii=True)
    # Final defense-in-depth scrub preventing raw secrets from reaching SSE clients.
    encoded = scrub_text(encoded)
    return f"event: {event}\ndata: {encoded}\n\n"


def format_keepalive() -> str:
    """SSE comment heartbeat keeping proxies/load balancers open."""
    return ": keep-alive\n\n"
