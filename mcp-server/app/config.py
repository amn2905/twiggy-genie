"""Environment-driven settings for Twiggy MCP Server."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration loaded solely from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    service_name: str = "Twiggy MCP Server"
    service_version: str = "0.3.0"
    app_env: str = Field(default="development", alias="APP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    commerce_api_base_url: str = Field(
        default="http://localhost:8000", alias="COMMERCE_API_BASE_URL"
    )
    internal_service_secret: str = Field(default="", alias="INTERNAL_SERVICE_SECRET")
    request_timeout_seconds: float = Field(
        default=15.0, alias="MCP_REQUEST_TIMEOUT_SECONDS", gt=1.0, le=120.0
    )

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:6274", "http://127.0.0.1:6274"],
        alias="MCP_CORS_ORIGINS",
    )
    allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["localhost:*", "127.0.0.1:*", "[::1]:*", "mcp-server:*"],
        alias="MCP_ALLOWED_HOSTS",
    )
    enable_dns_rebinding_protection: bool = Field(
        default=True, alias="MCP_ENABLE_DNS_REBINDING_PROTECTION"
    )
    redis_url: str = Field(default="", alias="REDIS_URL")
    rate_limit_per_minute: int = Field(default=120, alias="MCP_RATE_LIMIT_PER_MINUTE", ge=1, le=5000)
    max_request_body_bytes: int = Field(
        default=1_048_576, alias="MCP_MAX_REQUEST_BODY_BYTES", ge=1024, le=10_485_760
    )

    @field_validator("commerce_api_base_url")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        return value.strip().rstrip("/")

    @field_validator("cors_origins", "allowed_hosts", mode="before")
    @classmethod
    def _parse_csv_list(cls, value: object) -> list[str]:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return []

    @field_validator("log_level")
    @classmethod
    def _upper_log_level(cls, value: str) -> str:
        return value.strip().upper()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
