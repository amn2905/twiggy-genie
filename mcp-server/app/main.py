"""ASGI entrypoint exposing /mcp (Streamable HTTP), /health, and /ready."""

from __future__ import annotations

from contextlib import asynccontextmanager

import httpx
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from app.actions import build_action_routes
from app.auth.middleware import McpAuthAndRequestMiddleware
from app.config import Settings, get_settings
from app.logging.setup import configure_logging
from app.server import build_mcp_server
from app.services.commerce_client import CommerceApiClient


def create_app(settings: Settings | None = None) -> Starlette:
    """Assemble Starlette host app mounting the official FastMCP Streamable HTTP app."""
    cfg = settings or get_settings()
    cfg.validate_production_safety()
    configure_logging(cfg.log_level)

    http_client = httpx.AsyncClient()
    commerce_client = CommerceApiClient(cfg, http_client)

    mcp = build_mcp_server(cfg, lambda: commerce_client)
    mcp_asgi_app = mcp.streamable_http_app()

    @asynccontextmanager
    async def lifespan(_app: Starlette):
        try:
            async with mcp.session_manager.run():
                yield
        finally:
            await http_client.aclose()

    async def health(_request: Request) -> JSONResponse:
        return JSONResponse(
            {
                "status": "ok",
                "service": cfg.service_name,
                "version": cfg.service_version,
                "transport": "streamable-http",
                "endpoint": "/mcp",
            }
        )

    async def ready(_request: Request) -> JSONResponse:
        api_ok = await commerce_client.check_health()
        status_code = 200 if api_ok else 503
        return JSONResponse(
            {
                "status": "ready" if api_ok else "degraded",
                "commerce_api_reachable": api_ok,
            },
            status_code=status_code,
        )

    middleware = [
        Middleware(
            CORSMiddleware,
            allow_origins=cfg.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Mcp-Session-Id", "MCP-Protocol-Version"],
            expose_headers=["Mcp-Session-Id", "X-Request-ID"],
        ),
        Middleware(
            McpAuthAndRequestMiddleware,
            settings=cfg,
            http_client=http_client,
        ),
    ]

    app = Starlette(
        routes=[
            Route("/health", endpoint=health, methods=["GET"]),
            Route("/ready", endpoint=ready, methods=["GET"]),
            # Non-tool MCP-layer endpoints (keep `tools/list` strictly at 8 tools).
            *build_action_routes(lambda: commerce_client),
            # Mounted at "/" with streamable_http_path="/mcp" so POST /mcp avoids 307 redirect.
            Mount("/", app=mcp_asgi_app),
        ],
        middleware=middleware,
        lifespan=lifespan,
    )
    return app


app = create_app()
