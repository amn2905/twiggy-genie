"""Tests for Genie Agent production fail-closed startup validation."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from app.config import Settings

_VALID_FERNET = Fernet.generate_key().decode("ascii")
_SYNTH_API_KEY = "prod-llm-synthetic-key-do-not-print-9876543210"


def _valid_prod_settings(**overrides) -> Settings:
    base = {
        "APP_ENV": "production",
        "LOG_LEVEL": "INFO",
        "GENIE_DATABASE_URL": "postgresql+psycopg://app_user:prod_pw@neon-host.example.com/twiggy?sslmode=require",
        "GENIE_ENCRYPTION_KEY": _VALID_FERNET,
        "COMMERCE_API_BASE_URL": "https://api.twiggy.example.com",
        "MCP_SERVER_URL": "https://mcp.twiggy.example.com/mcp",
        "GENIE_CORS_ORIGINS": "https://app.twiggy.example.com",
        "REDIS_URL": "rediss://redis.twiggy.example.com:6380/0",
        "GENIE_LLM_PROVIDER": "openai_compatible",
        "GENIE_LLM_BASE_URL": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "GENIE_LLM_API_KEY": _SYNTH_API_KEY,
        "GENIE_LLM_MODEL": "gemini-3.5-flash-lite",
    }
    base.update(overrides)
    return Settings(**base)


def test_valid_production_configuration_passes():
    _valid_prod_settings().validate_production_safety()


def test_safe_development_and_qa_configurations_pass():
    Settings(
        APP_ENV="development",
        GENIE_DATABASE_URL="postgresql+psycopg://twiggy:change_me_local_dev_password@localhost:5432/twiggy_genie",
        GENIE_ENCRYPTION_KEY="",
        LOG_LEVEL="DEBUG",
    ).validate_production_safety()
    Settings(
        APP_ENV="qa",
        GENIE_DATABASE_URL="postgresql+psycopg://twiggy_qa:qa_only@qa-postgres:5432/twiggy_genie_qa",
        GENIE_ENCRYPTION_KEY=_VALID_FERNET,
        REDIS_URL="",
    ).validate_production_safety()


@pytest.mark.parametrize(
    "overrides,expected_marker",
    [
        ({"GENIE_ENCRYPTION_KEY": ""}, "GENIE_ENCRYPTION_KEY"),
        ({"GENIE_ENCRYPTION_KEY": "not-a-valid-fernet-key"}, "GENIE_ENCRYPTION_KEY"),
        ({"GENIE_ENCRYPTION_KEY": "replace_with_fernet"}, "GENIE_ENCRYPTION_KEY"),
        ({"LOG_LEVEL": "DEBUG"}, "LOG_LEVEL"),
        ({"GENIE_DATABASE_URL": "postgresql+psycopg://u:p@localhost:5432/twiggy"}, "GENIE_DATABASE_URL"),
        ({"GENIE_DATABASE_URL": "postgresql+psycopg://u:change_me@db.example.com/twiggy"}, "GENIE_DATABASE_URL"),
        ({"COMMERCE_API_BASE_URL": "http://127.0.0.1:8000"}, "COMMERCE_API_BASE_URL"),
        ({"MCP_SERVER_URL": "http://localhost:8001/mcp"}, "MCP_SERVER_URL"),
        ({"GENIE_CORS_ORIGINS": ""}, "GENIE_CORS_ORIGINS"),
        ({"GENIE_CORS_ORIGINS": "*"}, "GENIE_CORS_ORIGINS"),
        ({"GENIE_CORS_ORIGINS": "http://app.twiggy.example.com"}, "https://"),
        ({"REDIS_URL": ""}, "REDIS_URL"),
        ({"GENIE_LLM_API_KEY": ""}, "GENIE_LLM_API_KEY"),
        ({"GENIE_LLM_API_KEY": "replace_with_your_llm_api_key"}, "GENIE_LLM_API_KEY"),
    ],
)
def test_unsafe_production_configurations_fail_closed_without_leaking_secrets(
    overrides, expected_marker, monkeypatch
):
    if overrides.get("GENIE_LLM_API_KEY") == "":
        monkeypatch.delenv("GENIE_LLM_API_KEY", raising=False)
        monkeypatch.delenv("LLM_API_KEY", raising=False)
    cfg = _valid_prod_settings(**overrides)
    with pytest.raises(ValueError) as exc_info:
        cfg.validate_production_safety()
    msg = str(exc_info.value)
    assert expected_marker in msg
    assert _VALID_FERNET not in msg
    assert _SYNTH_API_KEY not in msg
    assert "prod_pw" not in msg
