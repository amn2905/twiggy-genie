"""Application settings loaded strictly from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_ALLOWED_JWT_ALGORITHMS = frozenset({"HS256", "HS384", "HS512"})


def normalize_database_url(url: str) -> str:
    """Normalize PostgreSQL URLs to SQLAlchemy's psycopg v3 dialect.

    Compatible with Docker Compose PostgreSQL 18.6 and Neon PostgreSQL
    (preserving sslmode and other query parameters).
    """
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    if cleaned.startswith("postgresql+psycopg2://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql+psycopg2://") :]
    return cleaned


class Settings(BaseSettings):
    """Typed runtime configuration for Twiggy Commerce API."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Twiggy Commerce API"
    app_version: str = "0.2.0"
    app_env: str = Field(default="development", alias="APP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    database_url: str = Field(alias="DATABASE_URL")
    db_pool_size: int = Field(default=5, alias="DB_POOL_SIZE", ge=1, le=50)
    db_max_overflow: int = Field(default=10, alias="DB_MAX_OVERFLOW", ge=0, le=50)
    db_pool_timeout_seconds: int = Field(default=10, alias="DB_POOL_TIMEOUT_SECONDS", ge=1, le=120)
    db_pool_recycle_seconds: int = Field(default=300, alias="DB_POOL_RECYCLE_SECONDS", ge=30)
    db_connect_timeout_seconds: int = Field(default=5, alias="DB_CONNECT_TIMEOUT_SECONDS", ge=1)
    redis_max_connections: int = Field(default=50, alias="REDIS_MAX_CONNECTIONS", ge=5, le=200)

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"],
        alias="CORS_ORIGINS",
    )

    dataset_path: Path = Field(
        default=Path("../data/raw/twiggy_genie_v1"),
        alias="DATASET_PATH",
    )

    # Authentication & tokens
    jwt_secret_key: str = Field(default="", alias="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_access_token_expire_minutes: int = Field(
        default=60, alias="JWT_ACCESS_TOKEN_EXPIRE_MINUTES", ge=1, le=10080
    )
    mcp_token_default_expire_days: int = Field(
        default=30, alias="MCP_TOKEN_DEFAULT_EXPIRE_DAYS", ge=1, le=365
    )
    eval_token_expire_hours: int = Field(
        default=24, alias="EVAL_TOKEN_EXPIRE_HOURS", ge=1, le=168
    )
    internal_service_secret: str = Field(default="", alias="INTERNAL_SERVICE_SECRET")
    google_client_id: str = Field(default="", alias="GOOGLE_CLIENT_ID")

    # Checkout, fees & policy thresholds
    confirmation_ttl_minutes: int = Field(
        default=5, alias="CONFIRMATION_TTL_MINUTES", ge=1, le=60
    )
    high_value_order_threshold_inr: int = Field(
        default=2000, alias="HIGH_VALUE_ORDER_THRESHOLD_INR", ge=1
    )
    base_delivery_fee_inr: int = Field(default=35, alias="BASE_DELIVERY_FEE_INR", ge=0)
    service_fee_inr: int = Field(default=0, alias="SERVICE_FEE_INR", ge=0)

    # Delivery ETA model
    eta_avg_speed_kmh: float = Field(default=25.0, alias="ETA_AVG_SPEED_KMH", gt=1.0, le=120.0)
    eta_fallback_travel_minutes: int = Field(
        default=15, alias="ETA_FALLBACK_TRAVEL_MINUTES", ge=1, le=180
    )

    # Weather adapter (Open-Meteo free tier is strictly NON-COMMERCIAL, CC BY 4.0 attribution;
    # commercial deployments require a paid customer-api.open-meteo.com plan, self-hosting, or WEATHER_ENABLED=false).
    weather_enabled: bool = Field(default=True, alias="WEATHER_ENABLED")
    weather_provider: str = Field(default="open_meteo", alias="WEATHER_PROVIDER")
    open_meteo_base_url: str = Field(
        default="https://api.open-meteo.com/v1/forecast", alias="OPEN_METEO_BASE_URL"
    )
    open_meteo_api_key: str = Field(default="", alias="OPEN_METEO_API_KEY")
    weather_license_acknowledged: bool = Field(default=False, alias="WEATHER_LICENSE_ACKNOWLEDGED")
    weather_timeout_seconds: float = Field(
        default=4.0, alias="WEATHER_TIMEOUT_SECONDS", gt=0.5, le=30.0
    )
    weather_cache_ttl_seconds: int = Field(
        default=900, alias="WEATHER_CACHE_TTL_SECONDS", ge=30, le=86400
    )
    default_timezone: str = Field(default="Asia/Kolkata", alias="DEFAULT_TIMEZONE")

    # Production hardening: cookies, CSRF, Redis rate limiting, request body limits
    cookie_auth_enabled: bool = Field(default=True, alias="COOKIE_AUTH_ENABLED")
    cookie_secure: bool = Field(default=False, alias="COOKIE_SECURE")
    cookie_samesite: str = Field(default="lax", alias="COOKIE_SAMESITE")
    cookie_access_name: str = Field(default="twiggy_access_token", alias="COOKIE_ACCESS_NAME")
    cookie_csrf_name: str = Field(default="twiggy_csrf_token", alias="COOKIE_CSRF_NAME")
    redis_url: str = Field(default="", alias="REDIS_URL")
    rate_limit_enabled: bool = Field(default=True, alias="RATE_LIMIT_ENABLED")
    max_request_body_bytes: int = Field(default=1_048_576, alias="MAX_REQUEST_BODY_BYTES", ge=1024, le=10_485_760)

    # Order status simulator (simulation timings, not real restaurant SLAs)
    order_sim_enabled: bool = Field(default=True, alias="ORDER_SIM_ENABLED")
    order_sim_poll_seconds: float = Field(default=5.0, alias="ORDER_SIM_POLL_SECONDS", gt=0.5, le=300.0)
    order_sim_placed_to_accepted_seconds: int = Field(
        default=15, alias="ORDER_SIM_PLACED_TO_ACCEPTED_SECONDS", ge=0, le=3600
    )
    order_sim_accepted_to_preparing_seconds: int = Field(
        default=20, alias="ORDER_SIM_ACCEPTED_TO_PREPARING_SECONDS", ge=0, le=3600
    )
    order_sim_preparing_to_out_for_delivery_seconds: int = Field(
        default=25, alias="ORDER_SIM_PREPARING_TO_OUT_FOR_DELIVERY_SECONDS", ge=0, le=3600
    )
    order_sim_out_for_delivery_to_delivered_seconds: int = Field(
        default=30, alias="ORDER_SIM_OUT_FOR_DELIVERY_TO_DELIVERED_SECONDS", ge=0, le=3600
    )

    # Live order tracking SSE (durable PostgreSQL event log + Redis Pub/Sub live fan-out)
    order_sse_heartbeat_seconds: float = Field(
        default=10.0, alias="ORDER_SSE_HEARTBEAT_SECONDS", gt=0.5, le=60.0
    )
    order_sse_max_seconds: int = Field(
        default=300, alias="ORDER_SSE_MAX_SECONDS", ge=10, le=3600
    )
    order_sse_max_conns_per_user: int = Field(
        default=10, alias="ORDER_SSE_MAX_CONNS_PER_USER", ge=1, le=50
    )
    order_sse_lease_seconds: int = Field(
        default=45, alias="ORDER_SSE_LEASE_SECONDS", ge=5, le=300
    )
    order_event_retention_days: int = Field(
        default=30, alias="ORDER_EVENT_RETENTION_DAYS", ge=1, le=365
    )
    order_event_max_per_order: int = Field(
        default=50, alias="ORDER_EVENT_MAX_PER_ORDER", ge=5, le=500
    )

    @field_validator("database_url")
    @classmethod
    def _normalize_db_url(cls, value: str) -> str:
        normalized = normalize_database_url(value)
        if not normalized:
            raise ValueError("DATABASE_URL must not be empty.")
        return normalized

    @field_validator("jwt_algorithm")
    @classmethod
    def _validate_jwt_algorithm(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if cleaned not in _ALLOWED_JWT_ALGORITHMS:
            raise ValueError(f"Unsupported JWT_ALGORITHM '{value}'.")
        return cleaned

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> list[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]
        return []

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("cookie_samesite")
    @classmethod
    def _validate_samesite(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in {"lax", "strict", "none"}:
            raise ValueError("COOKIE_SAMESITE must be 'lax', 'strict', or 'none'.")
        return cleaned

    def validate_production_safety(self) -> None:
        """Fail fast on insecure defaults when APP_ENV == 'production' (never prints secrets)."""
        if self.app_env.strip().lower() != "production":
            return
        problems: list[str] = []
        weak_markers = ("replace_with", "change_me", "placeholder", "qa_only", "eval_only", "dev_only")
        weak_passwords = frozenset({"postgres", "password", "twiggy", "admin", "secret"})

        # A. Logging
        level = self.log_level.strip().upper()
        if level == "DEBUG" or level not in {"INFO", "WARNING", "WARN", "ERROR", "CRITICAL"}:
            problems.append("LOG_LEVEL must be INFO, WARNING, ERROR, or CRITICAL (never DEBUG) in production.")

        # B. Secrets
        if len(self.jwt_secret_key) < 32 or any(m in self.jwt_secret_key.lower() for m in weak_markers):
            problems.append("JWT_SECRET_KEY must be >= 32 non-placeholder chars in production.")
        if len(self.internal_service_secret) < 32 or any(m in self.internal_service_secret.lower() for m in weak_markers):
            problems.append("INTERNAL_SERVICE_SECRET must be >= 32 non-placeholder chars in production.")

        # C. Database URL (never include credentials or raw URL in error output)
        parsed_db = urlsplit(self.database_url.strip())
        db_host = (parsed_db.hostname or "").strip().lower()
        db_pass = (parsed_db.password or "").strip()
        if not parsed_db.scheme.startswith("postgresql") or not db_host:
            problems.append("DATABASE_URL must be a valid PostgreSQL connection URL in production.")
        elif db_host in {"localhost", "127.0.0.1", "::1", "0.0.0.0"}:
            problems.append("DATABASE_URL must not target a localhost or loopback address in production.")
        if not db_pass or db_pass.lower() in weak_passwords or any(m in db_pass.lower() for m in weak_markers):
            problems.append("DATABASE_URL must include a strong non-default password in production.")

        # D. CORS
        if not self.cors_origins:
            problems.append("CORS_ORIGINS must not be empty in production.")
        if "*" in self.cors_origins:
            problems.append("CORS_ORIGINS must not contain '*' when credentials are allowed.")
        if any(not origin.lower().startswith("https://") for origin in self.cors_origins):
            problems.append("CORS_ORIGINS must use https:// origins in production.")

        # E. Cookies, Redis & order simulator
        if self.cookie_auth_enabled and not self.cookie_secure:
            problems.append("COOKIE_SECURE must be true in production.")
        if self.cookie_samesite == "none" and not self.cookie_secure:
            problems.append("COOKIE_SAMESITE=none requires COOKIE_SECURE=true in production.")
        if self.rate_limit_enabled and not self.redis_url.strip():
            problems.append("REDIS_URL is required for distributed rate limiting in production.")
        if self.order_sim_enabled:
            problems.append("ORDER_SIM_ENABLED should be false in production.")

        # F. Weather licensing & endpoint security
        if self.weather_enabled:
            weather_url = self.open_meteo_base_url.strip().lower()
            weather_key = self.open_meteo_api_key.strip()
            if not weather_url.startswith("https://"):
                problems.append("OPEN_METEO_BASE_URL must use https:// when WEATHER_ENABLED=true in production.")
            if weather_key and any(m in weather_key.lower() for m in weak_markers):
                problems.append("OPEN_METEO_API_KEY must not be a placeholder value in production.")
            if (
                "api.open-meteo.com" in weather_url
                and not weather_key
                and not self.weather_license_acknowledged
            ):
                problems.append(
                    "WEATHER_ENABLED=true with free api.open-meteo.com is disallowed in production; "
                    "set WEATHER_ENABLED=false, configure a commercial OPEN_METEO_API_KEY, "
                    "or set WEATHER_LICENSE_ACKNOWLEDGED=true."
                )

        if problems:
            raise ValueError("Unsafe production configuration: " + " | ".join(problems))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
