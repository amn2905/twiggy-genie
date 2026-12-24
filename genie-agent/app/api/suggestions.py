"""Contextual suggestions proxy: GET /api/genie/suggestions (authoritative catalog stays in Commerce API)."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import AuthenticatedSession, get_authenticated_session, get_http_client
from app.config import Settings, get_settings

router = APIRouter(prefix="/api/genie/suggestions", tags=["suggestions"])


@router.get("", status_code=status.HTTP_200_OK)
async def get_genie_suggestions(
    max_budget: int | None = Query(default=None, gt=0, le=1000000),
    limit: int = Query(default=6, ge=1, le=20),
    auth: AuthenticatedSession = Depends(get_authenticated_session),
    settings: Settings = Depends(get_settings),
    http_client: httpx.AsyncClient = Depends(get_http_client),
) -> dict:
    """Proxy authenticated time- and weather-aware suggestions from Commerce API."""
    params: dict[str, int] = {"limit": limit}
    if max_budget is not None:
        params["max_budget"] = max_budget
    try:
        resp = await http_client.get(
            f"{settings.commerce_api_base_url}/api/suggestions",
            headers={"Authorization": f"Bearer {auth.raw_jwt}"},
            params=params,
            timeout=settings.http_timeout_seconds,
        )
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": {"code": "COMMERCE_API_UNAVAILABLE", "message": "Unable to load suggestions right now."}},
        ) from exc

    if resp.status_code != 200:
        raise HTTPException(
            status_code=resp.status_code,
            detail={"error": {"code": "SUGGESTIONS_FAILED", "message": "Unable to load contextual suggestions."}},
        )
    return resp.json()
