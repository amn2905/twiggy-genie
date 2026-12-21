"""Liveness and database readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import get_settings
from app.database.session import check_database_health
from app.schemas.health import DatabaseHealthResponse, HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
def health_check() -> HealthResponse:
    """Service liveness endpoint."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
    )


@router.get(
    "/api/health/database",
    response_model=DatabaseHealthResponse,
    status_code=status.HTTP_200_OK,
)
def database_health_check(db: Session = Depends(get_db)) -> DatabaseHealthResponse:
    """Verify live PostgreSQL connectivity via a lightweight SELECT 1 query."""
    info = check_database_health(db)
    return DatabaseHealthResponse(
        status="ok" if info["connected"] else "error",
        connected=bool(info["connected"]),
        database_name=str(info["database_name"]),
        server_version=str(info["server_version"]),
        latency_ms=float(info["latency_ms"]),
    )
