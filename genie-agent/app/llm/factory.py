"""Extensible provider factory (native Gemini / Anthropic adapters plug in here)."""

from __future__ import annotations

import httpx

from app.config import Settings
from app.llm.base import LLMProvider, LLMProviderError
from app.llm.openai_compatible import OpenAICompatibleProvider


def build_llm_provider(
    settings: Settings, *, http_client: httpx.AsyncClient | None = None
) -> LLMProvider:
    provider_name = settings.llm_provider.strip().lower()
    if provider_name in {"openai_compatible", "openai", "openrouter"}:
        return OpenAICompatibleProvider(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            http_client=http_client,
        )
    raise LLMProviderError(
        "LLM_PROVIDER_UNSUPPORTED",
        f"LLM provider '{settings.llm_provider}' is not implemented yet. "
        "Use 'openai_compatible' (OpenAI, OpenRouter, or compatible API).",
    )
