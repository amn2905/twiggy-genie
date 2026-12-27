"""Structured JSON logging with request-ID propagation and secret redaction."""

from __future__ import annotations

import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)

_SECRET_VALUE_RE = re.compile(
    r"(tg_mcp_[A-Za-z0-9_-]+|tg_conf_[A-Za-z0-9_-]+|tg_inv_[A-Za-z0-9_-]+|tg_grp_[A-Za-z0-9_-]+"
    r"|gsk_[A-Za-z0-9_-]{16,}|sk-[A-Za-z0-9_-]{16,}|AIza[A-Za-z0-9_-]{20,}|AQ\.[A-Za-z0-9_-]{20,}"
    r"|eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)"
)
_BEARER_HEADER_RE = re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/-]+=*")
_URL_CRED_RE = re.compile(r"((?:postgres(?:ql)?(?:\+\w+)?|rediss?)://)[^:\s/@]+:[^@\s]+@")


def scrub_text(text: str) -> str:
    redacted = _URL_CRED_RE.sub(r"\1[REDACTED]@", text)
    redacted = _BEARER_HEADER_RE.sub(r"\1[REDACTED]", redacted)
    return _SECRET_VALUE_RE.sub("[REDACTED]", redacted)


class _SecretScrubFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = scrub_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(scrub_text(a) if isinstance(a, str) else a for a in record.args)
            elif isinstance(record.args, dict):
                record.args = {
                    k: scrub_text(v) if isinstance(v, str) else v for k, v in record.args.items()
                }
        return True

_REDACTED_KEYS = frozenset(
    {
        "authorization",
        "cookie",
        "set-cookie",
        "password",
        "password_hash",
        "token",
        "access_token",
        "token_hash",
        "secret",
        "api_key",
        "jwt_secret_key",
        "internal_service_secret",
        "x-internal-service-secret",
        "confirmation_id",
        "confirmation_id_hash",
        "invite_token",
        "invite_token_hash",
        "member_token",
        "access_token_hash",
        "database_url",
    }
)


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: "[REDACTED]" if str(k).lower() in _REDACTED_KEYS else _redact(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if isinstance(value, str):
        return scrub_text(value)
    return value


class JsonLogFormatter(logging.Formatter):
    """Formats log records as single-line JSON."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": scrub_text(record.getMessage()),
        }
        req_id = request_id_ctx.get()
        if req_id:
            payload["request_id"] = req_id

        extra_fields = getattr(record, "extra_fields", None)
        if isinstance(extra_fields, dict):
            payload.update(_redact(extra_fields))

        if record.exc_info:
            payload["exception"] = scrub_text(self.formatException(record.exc_info))

        return json.dumps(payload, default=str, ensure_ascii=True)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with structured JSON output to stdout."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter())

    root.handlers.clear()
    root.addHandler(handler)
    scrub_filter = _SecretScrubFilter()
    logging.getLogger("uvicorn.access").addFilter(scrub_filter)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
