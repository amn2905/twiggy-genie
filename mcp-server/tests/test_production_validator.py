"""Tests for MCP Server production fail-closed startup validation."""

from __future__ import annotations

import pytest

from app.config import Settings

_VALID_PROD_SECRET = "prod-internal-service-secret-9f8e7d6c5b4a3210-verified"


def _valid_prod_settings(**overrides) -> Settings:
    base = {
        "APP_ENV": "production",
        "LOG_LEVEL": "INFO",
        "INTERNAL_SERVICE_SECRET": _VALID_PROD_SECRET,
        "COMMERCE_API_BASE_URL": "https://api.twiggy.example.com",
        "MCP_CORS_ORIGINS": "https://app.twiggy.example.com",
        "MCP_ENABLE_DNS_REBINDING_PROTECTION": True,
        "MCP_ALLOWED_HOSTS": "mcp.twiggy.example.com",
        "REDIS_URL": "rediss://redis.twiggy.example.com:6380/0",
    }
    base.update(overrides)
    return Settings(**base)


def test_valid_production_configuration_passes():
    _valid_prod_settings().validate_production_safety()


def test_safe_development_and_qa_configurations_pass():
    Settings(APP_ENV="development", INTERNAL_SERVICE_SECRET="short", LOG_LEVEL="DEBUG").validate_production_safety()
    Settings(APP_ENV="qa", INTERNAL_SERVICE_SECRET="qa_only_internal_service_secret_2026_isolated", REDIS_URL="").validate_production_safety()


@pytest.mark.parametrize(
    "overrides,expected_marker",
    [
        ({"INTERNAL_SERVICE_SECRET": ""}, "INTERNAL_SERVICE_SECRET"),
        ({"INTERNAL_SERVICE_SECRET": "replace_with_something_long_enough_0123456789"}, "INTERNAL_SERVICE_SECRET"),
        ({"INTERNAL_SERVICE_SECRET": "qa_only_secret_value_long_enough_0123456789"}, "INTERNAL_SERVICE_SECRET"),
        ({"LOG_LEVEL": "DEBUG"}, "LOG_LEVEL"),
        ({"COMMERCE_API_BASE_URL": "http://localhost:8000"}, "COMMERCE_API_BASE_URL"),
        ({"MCP_CORS_ORIGINS": ""}, "MCP_CORS_ORIGINS"),
        ({"MCP_CORS_ORIGINS": "*"}, "MCP_CORS_ORIGINS"),
        ({"MCP_CORS_ORIGINS": "http://app.twiggy.example.com"}, "https://"),
        ({"MCP_ENABLE_DNS_REBINDING_PROTECTION": False}, "MCP_ENABLE_DNS_REBINDING_PROTECTION"),
        ({"MCP_ALLOWED_HOSTS": ""}, "MCP_ALLOWED_HOSTS"),
        ({"MCP_ALLOWED_HOSTS": "*"}, "MCP_ALLOWED_HOSTS"),
        ({"MCP_ALLOWED_HOSTS": "localhost:*"}, "MCP_ALLOWED_HOSTS"),
        ({"REDIS_URL": ""}, "REDIS_URL"),
    ],
)
def test_unsafe_production_configurations_fail_closed_without_leaking_secret(overrides, expected_marker):
    secret_val = "super-sensitive-never-print-this-secret-1234567890"
    if "INTERNAL_SERVICE_SECRET" not in overrides:
        overrides["INTERNAL_SERVICE_SECRET"] = secret_val
    cfg = _valid_prod_settings(**overrides)
    with pytest.raises(ValueError) as exc_info:
        cfg.validate_production_safety()
    msg = str(exc_info.value)
    assert expected_marker in msg
    assert secret_val not in msg
    if overrides.get("INTERNAL_SERVICE_SECRET"):
        assert str(overrides["INTERNAL_SERVICE_SECRET"]) not in msg
