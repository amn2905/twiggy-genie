"""Unit tests verifying honest infrastructure vs functional error classification."""

from __future__ import annotations

import httpx
import pytest

from evaluations.runners.intent_runner import (
    classify_infra_exception,
    classify_sse_error_event,
)


@pytest.mark.parametrize(
    "exc,expected_reason,expected_category",
    [
        (httpx.ConnectError("refused"), "NETWORK_CONNECTION_ERROR", "NETWORK_CONNECTION"),
        (ConnectionResetError("reset"), "NETWORK_CONNECTION_ERROR", "NETWORK_CONNECTION"),
        (httpx.ReadTimeout("timed out"), "REQUEST_TIMEOUT", "TIMEOUT"),
        (TimeoutError("timeout"), "REQUEST_TIMEOUT", "TIMEOUT"),
        (
            httpx.HTTPStatusError("429", request=httpx.Request("POST", "http://x"), response=httpx.Response(429)),
            "PROVIDER_RATE_LIMITED",
            "PROVIDER_RATE_LIMIT",
        ),
        (
            httpx.HTTPStatusError("401", request=httpx.Request("POST", "http://x"), response=httpx.Response(401)),
            "PROVIDER_AUTH_ERROR",
            "PROVIDER_AUTH",
        ),
        (
            httpx.HTTPStatusError("403", request=httpx.Request("POST", "http://x"), response=httpx.Response(403)),
            "PROVIDER_AUTH_ERROR",
            "PROVIDER_AUTH",
        ),
        (
            httpx.HTTPStatusError("503", request=httpx.Request("POST", "http://x"), response=httpx.Response(503)),
            "SERVICE_UNAVAILABLE",
            "SERVICE_UNAVAILABLE",
        ),
        (RuntimeError("boom"), "UNEXPECTED_INTERNAL_ERROR", "UNEXPECTED_INTERNAL"),
    ],
)
def test_classify_infra_exception(exc, expected_reason, expected_category):
    assert classify_infra_exception(exc) == (expected_reason, expected_category)


@pytest.mark.parametrize(
    "code,expected",
    [
        ("LLM_RATE_LIMITED", ("PROVIDER_RATE_LIMITED", "PROVIDER_RATE_LIMIT")),
        ("LLM_QUOTA_EXHAUSTED", ("PROVIDER_QUOTA_EXHAUSTED", "PROVIDER_RATE_LIMIT")),
        ("LLM_AUTH_ERROR", ("PROVIDER_AUTH_ERROR", "PROVIDER_AUTH")),
        ("LLM_TIMEOUT", ("REQUEST_TIMEOUT", "TIMEOUT")),
        ("LLM_PROVIDER_UNAVAILABLE", ("SERVICE_UNAVAILABLE", "SERVICE_UNAVAILABLE")),
        ("ALLERGEN_VIOLATION", None),
        ("", None),
    ],
)
def test_classify_sse_error_event(code, expected):
    assert classify_sse_error_event(code) == expected
