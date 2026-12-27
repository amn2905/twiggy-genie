"""SQLAlchemy engine and session factory (Docker Postgres 18.6 & Neon-compatible)."""

from __future__ import annotations

import time
from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy 2.0 engine configured for PostgreSQL reliability."""
    settings = get_settings()
    url = database_url or settings.database_url
    connect_args: dict[str, object] = {}
    if url.startswith("postgresql"):
        connect_args["connect_timeout"] = settings.db_connect_timeout_seconds

    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_recycle=settings.db_pool_recycle_seconds,
        connect_args=connect_args,
        future=True,
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return cached process-wide SQLAlchemy engine."""
    return create_db_engine()


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Return cached session factory bound to the primary engine."""
    return sessionmaker(
        bind=get_engine(),
        class_=Session,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_database_health(session: Session) -> dict[str, object]:
    """Run a lightweight parameterized query verifying live DB connectivity."""
    started = time.perf_counter()
    row = session.execute(
        text("SELECT 1 AS ok, current_database() AS database_name, version() AS server_version")
    ).mappings().one()
    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    return {
        "connected": row["ok"] == 1,
        "database_name": str(row["database_name"]),
        "server_version": str(row["server_version"]),
        "latency_ms": latency_ms,
    }
