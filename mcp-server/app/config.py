"""Environment-driven settings for Twiggy MCP Server."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _expand_allowed_hosts(hosts: list[str], render_hostname: str = "") -> list[str]:
    """Normalize allowed Host entries and include bare hostnames for `:*` and Render."""
    expanded: list[str] = []

    def _add(raw: str) -> None:
        cleaned = raw.strip()
        if not cleaned:
            return
        if "://" in cleaned:
            cleaned = urlsplit(cleaned).netloc or cleaned
        cleaned = cleaned.rstrip("/")
        if cleaned and cleaned not in expanded:
            expanded.append(cleaned)
        # MCP SDK's `host:*` check requires an explicit port; also permit the bare hostname
        # for standard HTTPS/reverse-proxy requests (e.g., Render port 443 without `:443`).
        if cleaned.endswith(":*") and len(cleaned) > 2:
            bare = cleaned[:-2]
            if bare and bare not in expanded:
                expanded.append(bare)

    for entry in hosts:
        _add(entry)
    rh = render_hostname.strip()
    if rh:
        _add(rh)
        if ":" not in rh:
            _add(f"{rh}:*")
    return expanded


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
    render_external_hostname: str = Field(default="", alias="RENDER_EXTERNAL_HOSTNAME")
    enable_dns_rebinding_protection: bool = Field(
        default=True, alias="MCP_ENABLE_DNS_REBINDING_PROTECTION"
    )

    @property
    def effective_allowed_hosts(self) -> list[str]:
        """Host allowlist passed to FastMCP TransportSecuritySettings."""
        return _expand_allowed_hosts(self.allowed_hosts, self.render_external_hostname)
    redis_url: str = Field(default="", alias="REDIS_URL")
    redis_max_connections: int = Field(default=50, alias="REDIS_MAX_CONNECTIONS", ge=5, le=200)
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

    def validate_production_safety(self) -> None:
        """Fail closed on unsafe defaults when APP_ENV == 'production' (never prints secrets)."""
        if self.app_env.strip().lower() != "production":
            return
        problems: list[str] = []
        weak_markers = ("replace_with", "change_me", "placeholder", "qa_only", "eval_only", "dev_only")
        sec = self.internal_service_secret.strip()
        if len(sec) < 32 or any(m in sec.lower() for m in weak_markers):
            problems.append("INTERNAL_SERVICE_SECRET must be >= 32 non-placeholder chars in production.")
        if self.log_level.strip().upper() == "DEBUG":
            problems.append("LOG_LEVEL must not be DEBUG in production.")
        api_url = self.commerce_api_base_url.strip().lower()
        if not api_url.startswith(("http://", "https://")) or "localhost" in api_url or "127.0.0.1" in api_url:
            problems.append("COMMERCE_API_BASE_URL must be a non-localhost http(s) URL in production.")
        if not self.cors_origins:
            problems.append("MCP_CORS_ORIGINS must not be empty in production.")
        if "*" in self.cors_origins:
            problems.append("MCP_CORS_ORIGINS must not contain '*' when credentials are allowed.")
        if any(not o.lower().startswith("https://") for o in self.cors_origins):
            problems.append("MCP_CORS_ORIGINS must use https:// origins in production.")
        if not self.enable_dns_rebinding_protection:
            problems.append("MCP_ENABLE_DNS_REBINDING_PROTECTION must be true in production.")
        if not self.allowed_hosts:
            problems.append("MCP_ALLOWED_HOSTS must not be empty in production.")
        if any(h == "*" or h.startswith(("localhost", "127.0.0.1", "[::1]")) for h in self.allowed_hosts):
            problems.append("MCP_ALLOWED_HOSTS must pin production hostnames (no '*' or localhost).")
        if not self.redis_url.strip():
            problems.append("REDIS_URL is required for distributed rate limiting in production.")
        if problems:
            raise ValueError("Unsafe MCP production configuration: " + " | ".join(problems))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
