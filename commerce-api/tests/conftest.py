"""Pytest fixtures providing isolated PostgreSQL database sessions and TestClient."""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_db
from app.core.config import get_settings, normalize_database_url
from app.main import create_app

COMMERCE_API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = COMMERCE_API_ROOT.parent
OFFICIAL_DATASET_PATH = REPO_ROOT / "data" / "raw" / "twiggy_genie_v1"

TEST_JWT_SECRET = "test-jwt-secret-key-not-for-production-0123456789"
TEST_INTERNAL_SECRET = "test-internal-service-secret-not-for-production-987654"

_TABLES_TRUNCATE_SQL = text(
    """
    TRUNCATE TABLE
        order_status_history,
        order_items,
        orders,
        order_confirmations,
        cart_items,
        carts,
        dishes,
        restaurants,
        revoked_tokens,
        mcp_tokens,
        user_profiles,
        users
    CASCADE
    """
)


def _resolve_test_database_url() -> str:
    explicit = os.getenv("TEST_DATABASE_URL")
    if explicit:
        return normalize_database_url(explicit)
    base = normalize_database_url(
        os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://twiggy:change_me_local_dev_password@localhost:5432/twiggy_genie",
        )
    )
    url = make_url(base)
    db_name = url.database or "twiggy_genie"
    if "test" not in db_name.lower():
        url = url.set(database=f"{db_name}_test")
    return url.render_as_string(hide_password=False)


def _ensure_test_database_exists(test_url: str) -> None:
    parsed = make_url(test_url)
    db_name = parsed.database or ""
    if "test" not in db_name.lower():
        raise RuntimeError(
            f"Refusing to run destructive test setup on non-test database '{db_name}'."
        )
    admin_url = parsed.set(database="postgres")
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT", pool_pre_ping=True)
    try:
        with admin_engine.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": db_name},
            ).scalar()
            if not exists:
                safe_ident = db_name.replace('"', '""')
                conn.execute(text(f'CREATE DATABASE "{safe_ident}"'))
    finally:
        admin_engine.dispose()


@pytest.fixture(scope="session")
def test_database_url() -> str:
    return _resolve_test_database_url()


@pytest.fixture(scope="session")
def alembic_config(test_database_url: str) -> Config:
    cfg = Config(str(COMMERCE_API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(COMMERCE_API_ROOT / "migrations"))
    return cfg


@pytest.fixture(scope="session")
def monkeypatch_session():
    from _pytest.monkeypatch import MonkeyPatch

    mp = MonkeyPatch()
    yield mp
    mp.undo()


@pytest.fixture(scope="session")
def migrated_engine(test_database_url: str, alembic_config: Config, monkeypatch_session):
    _ensure_test_database_exists(test_database_url)
    monkeypatch_session.setenv("DATABASE_URL", test_database_url)
    monkeypatch_session.setenv("JWT_SECRET_KEY", TEST_JWT_SECRET)
    monkeypatch_session.setenv("INTERNAL_SERVICE_SECRET", TEST_INTERNAL_SECRET)
    monkeypatch_session.setenv("ORDER_SIM_ENABLED", "false")
    monkeypatch_session.setenv("BASE_DELIVERY_FEE_INR", "35")
    monkeypatch_session.setenv("SERVICE_FEE_INR", "0")
    monkeypatch_session.setenv("CONFIRMATION_TTL_MINUTES", "5")
    monkeypatch_session.setenv("HIGH_VALUE_ORDER_THRESHOLD_INR", "2000")
    get_settings.cache_clear()

    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")

    engine = create_engine(test_database_url, pool_pre_ping=True, future=True)
    yield engine
    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture()
def db_session(migrated_engine) -> Generator[Session, None, None]:
    factory = sessionmaker(
        bind=migrated_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    session = factory()
    session.execute(_TABLES_TRUNCATE_SQL)
    session.commit()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def api_client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
