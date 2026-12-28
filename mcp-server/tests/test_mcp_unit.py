"""Unit tests for MCP server configuration, tool registration, error codes, and auth parsing."""

from __future__ import annotations

import json

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from app.auth.middleware import _parse_bearer_token
from app.config import Settings
from app.logging.setup import _redact
from app.server import build_mcp_server
from app.services.error_handler import McpDomainError, raise_tool_error

EXPECTED_EIGHT_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


@pytest.mark.asyncio
async def test_server_exposes_exact_eight_tools_and_no_user_id_or_bypass_args() -> None:
    settings = Settings(INTERNAL_SERVICE_SECRET="unit-test-secret-0123456789")
    mcp = build_mcp_server(settings, lambda: None)  # type: ignore[arg-type,return-value]
    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert tool_names == EXPECTED_EIGHT_TOOLS
    assert len(tools) == 8

    forbidden_args = {
        "user_id",
        "override_budget",
        "budget_override_approved",
        "high_value_approved",
        "confirm_high_value",
        "skip_confirmation",
    }
    for tool in tools:
        props = set(tool.inputSchema.get("properties", {}).keys())
        assert forbidden_args.isdisjoint(props), f"Tool {tool.name} exposes forbidden arg(s): {props & forbidden_args}"
        assert tool.description and len(tool.description) > 20


def test_error_code_mapping_and_secret_redaction() -> None:
    with pytest.raises(ToolError) as exc:
        raise_tool_error(McpDomainError("DIETARY_VIOLATION", "Not veg", status_code=409))
    parsed = json.loads(str(exc.value))
    assert parsed["error"]["code"] == "DIETARY_RESTRICTION"

    with pytest.raises(ToolError) as exc2:
        raise_tool_error(McpDomainError("BUDGET_OVERRIDE_REQUIRED", "Over budget", status_code=409))
    assert json.loads(str(exc2.value))["error"]["code"] == "BUDGET_APPROVAL_REQUIRED"

    with pytest.raises(ToolError) as exc3:
        raise_tool_error(McpDomainError("HIGH_VALUE_CONFIRMATION_REQUIRED", "Over 2000", status_code=409))
    assert json.loads(str(exc3.value))["error"]["code"] == "HIGH_VALUE_APPROVAL_REQUIRED"

    with pytest.raises(ToolError) as exc4:
        raise_tool_error(McpDomainError("CART_MODIFIED_AFTER_PREVIEW", "Changed", status_code=409))
    assert json.loads(str(exc4.value))["error"]["code"] == "CART_MODIFIED"

    with pytest.raises(ToolError) as exc5:
        raise_tool_error(McpDomainError("ORDER_NOT_CANCELLABLE", "Too late", status_code=409))
    assert json.loads(str(exc5.value))["error"]["code"] == "ORDER_CANNOT_BE_CANCELLED"

    redacted = _redact(
        {
            "Authorization": "Bearer secret",
            "token": "tg_mcp_123",
            "x-internal-service-secret": "abc",
            "nested": {"confirmation_id": "tg_conf_xyz", "safe": "ok"},
        }
    )
    assert redacted["Authorization"] == "[REDACTED]"
    assert redacted["token"] == "[REDACTED]"
    assert redacted["x-internal-service-secret"] == "[REDACTED]"
    assert redacted["nested"]["confirmation_id"] == "[REDACTED]"
    assert redacted["nested"]["safe"] == "ok"


def test_parse_bearer_token() -> None:
    assert _parse_bearer_token("Bearer tg_mcp_abc123") == "tg_mcp_abc123"
    assert _parse_bearer_token("bearer tg_mcp_abc123") == "tg_mcp_abc123"
    assert _parse_bearer_token("Basic abc123") == ""
    assert _parse_bearer_token("Bearer   ") == ""
    assert _parse_bearer_token("") == ""


def test_secret_scrub_extended_and_action_scope_guard() -> None:
    from types import SimpleNamespace

    from app.actions import _require_order_scope
    from app.logging.setup import scrub_text

    sample = "gsk_FakeTestKeyValue12345678 tg_inv_FakeInviteToken12345 tg_grp_FakeMemberToken12345"
    assert scrub_text(sample) == "[REDACTED] [REDACTED] [REDACTED]"

    ro_resp = _require_order_scope(SimpleNamespace(scopes=("mcp:read",)))
    assert ro_resp is not None and ro_resp.status_code == 403
    assert _require_order_scope(SimpleNamespace(scopes=("mcp:read", "mcp:order"))) is None


@pytest.mark.asyncio
async def test_transport_security_allows_render_host_and_normalizes_entries() -> None:
    from mcp.server.transport_security import TransportSecurityMiddleware, TransportSecuritySettings
    from starlette.datastructures import Headers
    from starlette.requests import Request

    def _req(host: str, origin: str | None = None) -> Request:
        raw_headers = [(b"host", host.encode("latin-1")), (b"content-type", b"application/json")]
        if origin is not None:
            raw_headers.append((b"origin", origin.encode("latin-1")))
        return Request({"type": "http", "method": "POST", "path": "/mcp", "headers": raw_headers})

    # 1. Explicit `host:*` and URL-form values match bare HTTPS Host header without port.
    cfg = Settings(
        INTERNAL_SERVICE_SECRET="unit-test-secret-0123456789",
        MCP_ALLOWED_HOSTS="twiggy-mcp-server-lf5o.onrender.com:*,https://custom.example.com/",
        MCP_CORS_ORIGINS="https://twiggy-genie.vercel.app",
    )
    mw = TransportSecurityMiddleware(
        TransportSecuritySettings(
            enable_dns_rebinding_protection=cfg.enable_dns_rebinding_protection,
            allowed_hosts=cfg.effective_allowed_hosts,
            allowed_origins=cfg.cors_origins,
        )
    )
    assert await mw.validate_request(_req("twiggy-mcp-server-lf5o.onrender.com"), is_post=True) is None
    assert await mw.validate_request(_req("twiggy-mcp-server-lf5o.onrender.com:443"), is_post=True) is None
    assert await mw.validate_request(_req("custom.example.com"), is_post=True) is None
    assert (
        await mw.validate_request(
            _req("twiggy-mcp-server-lf5o.onrender.com", origin="https://twiggy-genie.vercel.app"),
            is_post=True,
        )
        is None
    )
    bad = await mw.validate_request(_req("evil.attacker.example"), is_post=True)
    assert bad is not None and bad.status_code == 421

    # 2. Render's auto-injected RENDER_EXTERNAL_HOSTNAME is allowed automatically.
    cfg_render = Settings(
        INTERNAL_SERVICE_SECRET="unit-test-secret-0123456789",
        RENDER_EXTERNAL_HOSTNAME="twiggy-mcp-server-lf5o.onrender.com",
    )
    assert "twiggy-mcp-server-lf5o.onrender.com" in cfg_render.effective_allowed_hosts
    assert "twiggy-mcp-server-lf5o.onrender.com:*" in cfg_render.effective_allowed_hosts

