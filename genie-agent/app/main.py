"""FastAPI entrypoint for Genie Agent API (port 8002)."""

from __future__ import annotations

import re
import time
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from app.api import chat, conversations, health, suggestions
from app.api.deps import build_cipher_from_settings, get_db
from app.config import Settings, get_settings
from app.conversations.database import create_genie_engine
from app.observability.logging import configure_logging, request_id_ctx
from app.observability.metrics import UserRequestLimiter
from sqlalchemy.orm import sessionmaker

_SAFE_REQ_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        incoming = request.headers.get("X-Request-ID", "").strip()
        req_id = incoming if incoming and _SAFE_REQ_ID_RE.match(incoming) else str(uuid.uuid4())
        tok = request_id_ctx.set(req_id)
        t0 = time.perf_counter()
        try:
            resp = await call_next(request)
        finally:
            request_id_ctx.reset(tok)
        resp.headers["X-Request-ID"] = req_id
        return resp


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    override_engine = create_genie_engine(cfg.database_url) if settings is not None else None
    override_session_factory = (
        sessionmaker(
            bind=override_engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
        if override_engine is not None
        else None
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.http_client = httpx.AsyncClient()
        app.state.cipher = build_cipher_from_settings(cfg)
        app.state.rate_limiter = UserRequestLimiter(
            max_concurrent=cfg.max_concurrent_requests_per_user,
            max_per_minute=cfg.rate_limit_requests_per_minute,
        )
        try:
            yield
        finally:
            await app.state.http_client.aclose()
            if override_engine is not None:
                override_engine.dispose()

    app = FastAPI(
        title=cfg.service_name,
        version=cfg.service_version,
        description=(
            "Streaming conversational AI food-ordering agent connected strictly to "
            "Twiggy MCP Server via the official MCP Python SDK client."
        ),
        lifespan=lifespan,
    )

    if settings is not None:
        app.dependency_overrides[get_settings] = lambda: cfg
        if override_session_factory is not None:
            def _override_get_db():
                session = override_session_factory()
                try:
                    yield session
                finally:
                    session.close()

            app.dependency_overrides[get_db] = _override_get_db

    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    app.include_router(health.router)
    app.include_router(chat.router)
    app.include_router(conversations.router)
    app.include_router(suggestions.router)
    return app


app = create_app()
