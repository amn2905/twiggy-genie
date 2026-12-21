"""Health endpoint response schemas."""

from __future__ import annotations

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness response for GET /health."""

    status: str
    service: str
    version: str
    environment: str


class DatabaseHealthResponse(BaseModel):
    """Readiness response for GET /api/health/database."""

    status: str
    connected: bool
    database_name: str
    server_version: str
    latency_ms: float
