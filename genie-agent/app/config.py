"""Environment-driven settings for Genie Agent API."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Any

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import (
    BaseSettings,
    InitSettingsSource,
    NoDecode,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)


_LLM_ALIAS_NAMES = frozenset(
    {
        "genie_llm_provider",
        "genie_llm_base_url",
        "genie_llm_api_key",
        "genie_llm_model",
        "genie_llm_temperature",
        "genie_llm_max_tokens",
        "genie_llm_timeout",
        "llm_provider",
        "llm_base_url",
        "llm_api_key",
        "llm_model",
        "llm_temperature",
        "llm_max_tokens",
        "llm_timeout_seconds",
    }
)


def _strip_blank_llm_entries(source: dict[str, Any]) -> dict[str, Any]:
    return {
        k: v
        for k, v in source.items()
        if not (
            str(k).lower() in _LLM_ALIAS_NAMES
            and (v is None or (isinstance(v, str) and not v.strip()))
        )
    }


def _strip_blank_env_source(src: PydanticBaseSettingsSource) -> PydanticBaseSettingsSource:
    env_vars = getattr(src, "env_vars", None)
    if isinstance(env_vars, dict):
        src.env_vars = _strip_blank_llm_entries(env_vars)
    return src


def normalize_database_url(url: str) -> str:
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    if cleaned.startswith("postgresql+psycopg2://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql+psycopg2://") :]
    return cleaned


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        env_ignore_empty=True,
    )

    service_name: str = "Genie Agent API"
    service_version: str = "0.1.0"
    app_env: str = Field(default="development", alias="APP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # Agent-owned persistence (dedicated PostgreSQL schema `genie`, Neon-compatible).
    database_url: str = Field(
        validation_alias=AliasChoices("GENIE_DATABASE_URL", "DATABASE_URL"),
    )
    db_schema: str = Field(default="genie", alias="GENIE_DB_SCHEMA")
    db_pool_size: int = Field(default=5, alias="GENIE_DB_POOL_SIZE", ge=1, le=50)
    db_max_overflow: int = Field(default=10, alias="GENIE_DB_MAX_OVERFLOW", ge=0, le=50)
    db_pool_timeout_seconds: int = Field(default=10, alias="GENIE_DB_POOL_TIMEOUT_SECONDS", ge=1, le=120)
    db_connect_timeout_seconds: int = Field(default=5, alias="GENIE_DB_CONNECT_TIMEOUT_SECONDS", ge=1, le=60)

    # Authenticated encryption key (Fernet base64 URL-safe 32-byte key) for confirmation IDs at rest.
    encryption_key: str = Field(default="", alias="GENIE_ENCRYPTION_KEY")

    # Downstream services
    commerce_api_base_url: str = Field(
        default="http://localhost:8000", alias="COMMERCE_API_BASE_URL"
    )
    mcp_server_url: str = Field(default="http://localhost:8001/mcp", alias="MCP_SERVER_URL")
    http_timeout_seconds: float = Field(default=20.0, alias="GENIE_HTTP_TIMEOUT_SECONDS", gt=1.0)
    mcp_token_ttl_minutes: int = Field(
        default=10, alias="GENIE_MCP_TOKEN_TTL_MINUTES", ge=1, le=60
    )

    # LLM configuration (provider-independent; OpenAI-compatible default)
    llm_provider: str = Field(
        default="openai_compatible",
        validation_alias=AliasChoices("GENIE_LLM_PROVIDER", "LLM_PROVIDER"),
    )
    llm_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("GENIE_LLM_API_KEY", "LLM_API_KEY"),
    )
    llm_base_url: str = Field(
        default="https://api.openai.com/v1",
        validation_alias=AliasChoices("GENIE_LLM_BASE_URL", "LLM_BASE_URL"),
    )
    llm_model: str = Field(
        default="gpt-4o-mini",
        validation_alias=AliasChoices("GENIE_LLM_MODEL", "LLM_MODEL"),
    )
    llm_temperature: float = Field(
        default=0.2,
        validation_alias=AliasChoices("GENIE_LLM_TEMPERATURE", "LLM_TEMPERATURE"),
        ge=0.0,
        le=2.0,
    )
    llm_max_tokens: int = Field(
        default=1500,
        validation_alias=AliasChoices("GENIE_LLM_MAX_TOKENS", "LLM_MAX_TOKENS"),
        ge=64,
        le=8192,
    )
    llm_timeout_seconds: float = Field(
        default=60.0,
        validation_alias=AliasChoices("GENIE_LLM_TIMEOUT", "LLM_TIMEOUT_SECONDS"),
        gt=1.0,
    )
    # Optional verified pricing per 1M tokens (leave None to never fabricate cost).
    llm_input_cost_per_1m: float | None = Field(default=None, alias="GENIE_LLM_INPUT_COST_PER_1M")
    llm_output_cost_per_1m: float | None = Field(default=None, alias="GENIE_LLM_OUTPUT_COST_PER_1M")

    # Optional server-side multilingual STT proxy (Whisper-compatible; disabled unless key set).
    stt_api_key: str = Field(default="", alias="GENIE_STT_API_KEY")
    stt_base_url: str = Field(
        default="https://api.openai.com/v1", alias="GENIE_STT_BASE_URL"
    )
    stt_model: str = Field(default="whisper-1", alias="GENIE_STT_MODEL")
    stt_timeout_seconds: float = Field(default=25.0, alias="GENIE_STT_TIMEOUT", gt=1.0)
    max_stt_request_body_bytes: int = Field(
        default=3_000_000, alias="GENIE_MAX_STT_REQUEST_BODY_BYTES", ge=65_536, le=6_000_000
    )

    # Execution safety limits
    max_message_length: int = Field(default=2000, alias="GENIE_MAX_MESSAGE_LENGTH", ge=50, le=10000)
    max_history_messages: int = Field(default=20, alias="GENIE_MAX_HISTORY_MESSAGES", ge=2, le=100)
    max_tool_calls_per_turn: int = Field(default=10, alias="GENIE_MAX_TOOL_CALLS_PER_TURN", ge=1, le=25)
    max_agent_iterations: int = Field(default=8, alias="GENIE_MAX_AGENT_ITERATIONS", ge=1, le=15)
    tool_timeout_seconds: float = Field(default=15.0, alias="GENIE_TOOL_TIMEOUT_SECONDS", gt=1.0)
    max_concurrent_requests_per_user: int = Field(
        default=3, alias="GENIE_MAX_CONCURRENT_PER_USER", ge=1, le=20
    )
    rate_limit_requests_per_minute: int = Field(
        default=30, alias="GENIE_RATE_LIMIT_PER_MINUTE", ge=1, le=600
    )
    redis_url: str = Field(default="", alias="REDIS_URL")
    redis_max_connections: int = Field(default=50, alias="REDIS_MAX_CONNECTIONS", ge=5, le=200)
    cookie_access_name: str = Field(default="twiggy_access_token", alias="COOKIE_ACCESS_NAME")
    cookie_csrf_name: str = Field(default="twiggy_csrf_token", alias="COOKIE_CSRF_NAME")
    max_request_body_bytes: int = Field(
        default=262_144, alias="GENIE_MAX_REQUEST_BODY_BYTES", ge=1024, le=5_242_880
    )
    preference_memory_enabled: bool = Field(
        default=True, alias="GENIE_PREFERENCE_MEMORY_ENABLED"
    )

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"],
        validation_alias=AliasChoices("GENIE_CORS_ORIGINS", "CORS_ORIGINS"),
    )

    @property
    def mcp_base_url(self) -> str:
        """Root URL of mcp-server (strips trailing /mcp path)."""
        url = self.mcp_server_url.rstrip("/")
        if url.endswith("/mcp"):
            return url[:-4]
        return url

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        if isinstance(init_settings, InitSettingsSource):
            init_settings = InitSettingsSource(
                settings_cls, _strip_blank_llm_entries(init_settings.init_kwargs)
            )
        return (
            init_settings,
            _strip_blank_env_source(env_settings),
            _strip_blank_env_source(dotenv_settings),
            file_secret_settings,
        )

    @property
    def llm_configured(self) -> bool:
        key = self.llm_api_key.strip()
        low = key.lower()
        return (
            bool(key)
            and bool(self.llm_model.strip())
            and bool(self.llm_base_url.strip())
            and "replace_with" not in low
            and "placeholder" not in low
        )

    @property
    def stt_configured(self) -> bool:
        key = self.stt_api_key.strip()
        low = key.lower()
        return bool(key) and "replace_with" not in low and "placeholder" not in low

    @field_validator("database_url")
    @classmethod
    def _norm_db(cls, value: str) -> str:
        return normalize_database_url(value)

    @field_validator("commerce_api_base_url", "llm_base_url")
    @classmethod
    def _strip_slash(cls, value: str) -> str:
        return value.strip().rstrip("/")

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors(cls, value: object) -> list[str]:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return []

    def validate_production_safety(self) -> None:
        """Fail closed on unsafe defaults when APP_ENV == 'production' (never prints secrets)."""
        if self.app_env.strip().lower() != "production":
            return
        from cryptography.fernet import Fernet

        problems: list[str] = []
        weak_markers = ("replace_with", "change_me", "placeholder", "qa_only", "eval_only", "dev_only")
        if self.log_level.strip().upper() == "DEBUG":
            problems.append("LOG_LEVEL must not be DEBUG in production.")
        enc = self.encryption_key.strip()
        if not enc or any(m in enc.lower() for m in weak_markers):
            problems.append("GENIE_ENCRYPTION_KEY must be a valid non-placeholder Fernet key in production.")
        else:
            try:
                Fernet(enc.encode("utf-8"))
            except Exception:
                problems.append("GENIE_ENCRYPTION_KEY is not a valid Fernet key.")
        db_low = self.database_url.strip().lower()
        if not db_low or any(m in db_low for m in ("change_me", "qa_only", "eval_only", "localhost", "127.0.0.1")):
            problems.append("GENIE_DATABASE_URL must be a non-localhost non-default database URL in production.")
        for label, url_val in (
            ("COMMERCE_API_BASE_URL", self.commerce_api_base_url),
            ("MCP_SERVER_URL", self.mcp_server_url),
        ):
            u = url_val.strip().lower()
            if not u.startswith(("http://", "https://")) or "localhost" in u or "127.0.0.1" in u:
                problems.append(f"{label} must be a non-localhost http(s) URL in production.")
        if not self.cors_origins:
            problems.append("GENIE_CORS_ORIGINS must not be empty in production.")
        if "*" in self.cors_origins:
            problems.append("GENIE_CORS_ORIGINS must not contain '*' when credentials are allowed.")
        if any(not o.lower().startswith("https://") for o in self.cors_origins):
            problems.append("GENIE_CORS_ORIGINS must use https:// origins in production.")
        if not self.redis_url.strip():
            problems.append("REDIS_URL is required for distributed rate limiting in production.")
        if not self.llm_configured:
            problems.append("GENIE_LLM_API_KEY, GENIE_LLM_MODEL, and GENIE_LLM_BASE_URL must be configured in production.")
        if problems:
            raise ValueError("Unsafe Genie Agent production configuration: " + " | ".join(problems))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
