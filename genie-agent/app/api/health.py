"""Health and readiness endpoints for Genie Agent API."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_http_client
from app.config import Settings, get_settings
from app.conversations.database import check_db_health

router = APIRouter(tags=["health"])


@router.get("/health", status_code=status.HTTP_200_OK)
def health(settings: Settings = Depends(get_settings)) -> dict:
    return {
        "status": "ok",
        "service": settings.service_name,
        "version": settings.service_version,
        "llm_provider": settings.llm_provider,
        "llm_model": settings.llm_model,
        "llm_configured": settings.llm_configured,
        "stt_configured": settings.stt_configured,
    }


@router.get("/health/ready")
async def ready(
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    http_client: httpx.AsyncClient = Depends(get_http_client),
) -> dict:
    db_ok = False
    try:
        db_ok = check_db_health(db)
    except Exception:
        db_ok = False

    api_ok = False
    try:
        r = await http_client.get(f"{settings.commerce_api_base_url}/health", timeout=5.0)
        api_ok = r.status_code == 200
    except httpx.RequestError:
        api_ok = False

    mcp_ok = False
    try:
        r = await http_client.get(f"{settings.mcp_base_url}/ready", timeout=5.0)
        mcp_ok = r.status_code == 200
    except httpx.RequestError:
        mcp_ok = False

    crypto_ok = bool(settings.encryption_key and "replace_with" not in settings.encryption_key.lower())
    overall_ok = db_ok and api_ok and mcp_ok and crypto_ok
    if not overall_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "ready" if overall_ok else "degraded",
        "database_ok": db_ok,
        "commerce_api_ok": api_ok,
        "mcp_server_ok": mcp_ok,
        "encryption_configured": crypto_ok,
        "llm_configured": settings.llm_configured,
        "stt_configured": settings.stt_configured,
    }
