"""Async HTTP client delegating all MCP operations exclusively to Commerce API."""

from __future__ import annotations

from typing import Any

import httpx

from app.config import Settings
from app.logging.setup import request_id_ctx
from app.services.error_handler import McpDomainError


class CommerceApiClient:
    """Thin authenticated HTTP adapter to Twiggy Commerce API (zero DB access)."""

    def __init__(self, settings: Settings, http_client: httpx.AsyncClient) -> None:
        self.settings = settings
        self.http_client = http_client

    async def request(
        self,
        method: str,
        path: str,
        *,
        bearer_token: str,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        headers: dict[str, str] = {"Authorization": f"Bearer {bearer_token}"}
        req_id = request_id_ctx.get()
        if req_id:
            headers["X-Request-ID"] = req_id

        clean_params = (
            {k: v for k, v in params.items() if v is not None}
            if params
            else None
        )
        url = f"{self.settings.commerce_api_base_url}{path}"

        try:
            response = await self.http_client.request(
                method,
                url,
                headers=headers,
                params=clean_params,
                json=json_body,
                timeout=self.settings.request_timeout_seconds,
            )
        except httpx.RequestError as exc:
            raise McpDomainError(
                "COMMERCE_API_UNAVAILABLE",
                "Twiggy Commerce API is temporarily unreachable.",
                status_code=503,
            ) from exc

        if response.status_code >= 400:
            code = f"HTTP_{response.status_code}"
            message = "Request rejected by Commerce API."
            details: dict[str, Any] | None = None
            try:
                body = response.json()
                err = body.get("error")
                if isinstance(err, dict):
                    code = str(err.get("code") or code)
                    message = str(err.get("message") or message)
                    raw_details = err.get("details")
                    if isinstance(raw_details, dict):
                        details = raw_details
            except Exception:
                pass
            raise McpDomainError(
                code=code,
                message=message,
                status_code=response.status_code,
                details=details,
            )

        return response.json()

    async def check_health(self) -> bool:
        try:
            response = await self.http_client.get(
                f"{self.settings.commerce_api_base_url}/health",
                timeout=min(self.settings.request_timeout_seconds, 5.0),
            )
            return response.status_code == 200
        except httpx.RequestError:
            return False
