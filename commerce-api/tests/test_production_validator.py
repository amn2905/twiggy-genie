"""Unit tests for Commerce API fail-closed production validation and log redaction."""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.core.logging import scrub_text

_VALID_JWT = "prod-jwt-signing-secret-a1b2c3d4e5f6g7h8i9j0-verified"
_VALID_INTERNAL = "prod-internal-service-secret-0z9y8x7w6v5u4t3s2r1q-ok"
_VALID_DB_PASS = "Pr0dDbPass!9x8y7z6w5v4u"


def _valid_prod_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "APP_ENV": "production",
        "LOG_LEVEL": "INFO",
        "DATABASE_URL": f"postgresql+psycopg://twiggy_app:{_VALID_DB_PASS}@db.prod.example.com:5432/twiggy?sslmode=require",
        "JWT_SECRET_KEY": _VALID_JWT,
        "INTERNAL_SERVICE_SECRET": _VALID_INTERNAL,
        "CORS_ORIGINS": "https://app.twiggy.example.com",
        "COOKIE_AUTH_ENABLED": True,
        "COOKIE_SECURE": True,
        "COOKIE_SAMESITE": "lax",
        "REDIS_URL": "rediss://redis.prod.example.com:6380/0",
        "RATE_LIMIT_ENABLED": True,
        "ORDER_SIM_ENABLED": False,
        "WEATHER_ENABLED": False,
        "WEATHER_LICENSE_ACKNOWLEDGED": False,
        "OPEN_METEO_API_KEY": "",
        "OPEN_METEO_BASE_URL": "https://api.open-meteo.com/v1/forecast",
    }
    base.update(overrides)
    return Settings(**base)


def test_valid_production_configuration_passes() -> None:
    _valid_prod_settings().validate_production_safety()
    _valid_prod_settings(
        WEATHER_ENABLED=True,
        WEATHER_LICENSE_ACKNOWLEDGED=True,
    ).validate_production_safety()
    _valid_prod_settings(
        WEATHER_ENABLED=True,
        OPEN_METEO_BASE_URL="https://customer-api.open-meteo.com/v1/forecast",
        OPEN_METEO_API_KEY="commercial-key-value-live",
    ).validate_production_safety()
    _valid_prod_settings(
        WEATHER_ENABLED=True,
        OPEN_METEO_BASE_URL="https://weather.internal.example.com/v1/forecast",
    ).validate_production_safety()


def test_safe_development_and_qa_configurations_pass() -> None:
    Settings(
        APP_ENV="development",
        LOG_LEVEL="DEBUG",
        DATABASE_URL="postgresql+psycopg://twiggy:twiggy@localhost:5432/twiggy_genie",
        JWT_SECRET_KEY="short",
        INTERNAL_SERVICE_SECRET="short",
        CORS_ORIGINS="http://localhost:5173",
        COOKIE_SECURE=False,
        ORDER_SIM_ENABLED=True,
        WEATHER_ENABLED=True,
        REDIS_URL="",
    ).validate_production_safety()
    Settings(
        APP_ENV="qa",
        LOG_LEVEL="INFO",
        DATABASE_URL="postgresql+psycopg://twiggy_qa:qa_only_local_pass_2026_isolated@qa-postgres:5432/twiggy_genie_qa",
        JWT_SECRET_KEY="qa_only_jwt_secret_key_at_least_32_bytes_2026_isolated",
        INTERNAL_SERVICE_SECRET="qa_only_internal_service_secret_2026_isolated",
        CORS_ORIGINS="http://127.0.0.1:5175",
        COOKIE_SECURE=False,
        ORDER_SIM_ENABLED=True,
        WEATHER_ENABLED=True,
        REDIS_URL="redis://qa-redis:6379/0",
    ).validate_production_safety()


@pytest.mark.parametrize(
    ("overrides", "expected_marker"),
    [
        ({"LOG_LEVEL": "DEBUG"}, "LOG_LEVEL"),
        ({"LOG_LEVEL": "VERBOSE"}, "LOG_LEVEL"),
        ({"JWT_SECRET_KEY": ""}, "JWT_SECRET_KEY"),
        ({"JWT_SECRET_KEY": "replace_with_a_very_long_placeholder_secret_012345"}, "JWT_SECRET_KEY"),
        ({"INTERNAL_SERVICE_SECRET": ""}, "INTERNAL_SERVICE_SECRET"),
        ({"INTERNAL_SERVICE_SECRET": "qa_only_secret_longer_than_thirty_two_chars_123"}, "INTERNAL_SERVICE_SECRET"),
        ({"DATABASE_URL": f"postgresql+psycopg://twiggy:{_VALID_DB_PASS}@localhost:5432/twiggy"}, "loopback"),
        ({"DATABASE_URL": f"postgresql+psycopg://twiggy:{_VALID_DB_PASS}@127.0.0.1:5432/twiggy"}, "loopback"),
        ({"DATABASE_URL": f"postgresql+psycopg://twiggy:{_VALID_DB_PASS}@[::1]:5432/twiggy"}, "loopback"),
        ({"DATABASE_URL": "postgresql+psycopg://twiggy:postgres@db.prod.example.com:5432/twiggy"}, "password"),
        ({"DATABASE_URL": "postgresql+psycopg://twiggy:change_me_pass@db.prod.example.com:5432/twiggy"}, "password"),
        ({"DATABASE_URL": "postgresql+psycopg://twiggy@db.prod.example.com:5432/twiggy"}, "password"),
        ({"CORS_ORIGINS": ""}, "CORS_ORIGINS"),
        ({"CORS_ORIGINS": "*"}, "CORS_ORIGINS"),
        ({"CORS_ORIGINS": "http://app.twiggy.example.com"}, "https://"),
        ({"CORS_ORIGINS": "https://app.twiggy.example.com,http://insecure.example.com"}, "https://"),
        ({"COOKIE_SECURE": False}, "COOKIE_SECURE"),
        ({"COOKIE_SECURE": False, "COOKIE_AUTH_ENABLED": False, "COOKIE_SAMESITE": "none"}, "COOKIE_SAMESITE"),
        ({"REDIS_URL": ""}, "REDIS_URL"),
        ({"ORDER_SIM_ENABLED": True}, "ORDER_SIM_ENABLED"),
        ({"WEATHER_ENABLED": True, "OPEN_METEO_API_KEY": "", "WEATHER_LICENSE_ACKNOWLEDGED": False}, "WEATHER_ENABLED"),
        ({"WEATHER_ENABLED": True, "OPEN_METEO_BASE_URL": "http://weather.internal.example.com/v1/forecast"}, "https://"),
        ({"WEATHER_ENABLED": True, "OPEN_METEO_API_KEY": "replace_with_real_key"}, "OPEN_METEO_API_KEY"),
    ],
)
def test_unsafe_production_configurations_fail_closed_without_leaking_secrets(
    overrides: dict[str, object], expected_marker: str
) -> None:
    cfg = _valid_prod_settings(**overrides)
    with pytest.raises(ValueError) as exc_info:
        cfg.validate_production_safety()
    msg = str(exc_info.value)
    assert expected_marker in msg
    assert _VALID_JWT not in msg
    assert _VALID_INTERNAL not in msg
    assert _VALID_DB_PASS not in msg
    for secret_field in ("JWT_SECRET_KEY", "INTERNAL_SERVICE_SECRET", "OPEN_METEO_API_KEY"):
        val = overrides.get(secret_field)
        if isinstance(val, str) and len(val) >= 8:
            assert val not in msg


def test_scrub_text_redacts_jwts_bearer_api_keys_and_url_credentials() -> None:
    sample = (
        "Authorization: Bearer abc.def.ghi "
        "jwt=eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1c2VyMSJ9.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c "
        "mcp=tg_mcp_DUMMYSECRETVALUE123 "
        "db=postgresql+psycopg://appuser:SuperSecretPass!@db.example.com:5432/app "
        "redis=rediss://default:RedisSecretToken@cache.example.com:6380/0"
    )
    cleaned = scrub_text(sample)
    assert "abc.def.ghi" not in cleaned
    assert "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c" not in cleaned
    assert "tg_mcp_DUMMYSECRETVALUE123" not in cleaned
    assert "SuperSecretPass!" not in cleaned
    assert "RedisSecretToken" not in cleaned
    assert "[REDACTED]" in cleaned
