"""Twiggy Commerce API — FastAPI entrypoint with optional order-status simulator."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    auth,
    cart,
    checkout,
    eval as eval_routes,
    groups,
    health,
    internal,
    orders,
    preferences,
    profile,
    restaurants,
    suggestions,
)
from app.core.config import Settings, get_settings
from app.core.rate_limit import DistributedRateLimiter
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.database.session import get_session_factory
from app.services.order_events import order_event_broker
from app.services.order_simulator import run_simulator_loop


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    stop_event = asyncio.Event()
    sim_task: asyncio.Task[None] | None = None

    order_event_broker.configure_redis(
        settings.redis_url,
        max_connections=settings.redis_max_connections,
    )
    await order_event_broker.start_redis_listener()

    if settings.order_sim_enabled:
        sim_task = asyncio.create_task(
            run_simulator_loop(get_session_factory(), settings, stop_event)
        )
    try:
        yield
    finally:
        if sim_task is not None:
            stop_event.set()
            try:
                await asyncio.wait_for(sim_task, timeout=5.0)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                sim_task.cancel()
        await order_event_broker.stop_redis_listener()


def create_app() -> FastAPI:
    """Build and configure the FastAPI application instance."""
    settings = get_settings()
    settings.validate_production_safety()
    configure_logging(settings.log_level)
    rate_limiter = DistributedRateLimiter(
        settings.redis_url,
        key_prefix="twiggy:api:rl",
        max_connections=settings.redis_max_connections,
    )

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Authoritative PostgreSQL-backed commerce API for Twiggy Genie: "
            "auth, profiles, MCP/eval tokens, guardrails, cart, checkout, orders, groups, and suggestions."
        ),
        lifespan=lifespan,
    )
    app.state.rate_limiter = rate_limiter

    app.add_middleware(RequestContextMiddleware, settings=settings, rate_limiter=rate_limiter)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Request-ID",
            "X-CSRF-Token",
            "X-Group-Member-Token",
            "Last-Event-ID",
        ],
        expose_headers=["X-Request-ID"],
    )

    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(profile.router)
    app.include_router(eval_routes.router)
    app.include_router(internal.router)
    app.include_router(restaurants.router)
    app.include_router(cart.router)
    app.include_router(checkout.router)
    app.include_router(orders.router)
    app.include_router(preferences.router)
    app.include_router(groups.router)
    app.include_router(suggestions.router)

    return app


app = create_app()
