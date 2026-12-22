"""Optional live LLM provider smoke test (skipped cleanly when no API key is configured)."""

from __future__ import annotations

import pytest

from app.config import get_settings
from app.llm.base import ChatMessage, LLMTextDelta
from app.llm.factory import build_llm_provider


@pytest.mark.asyncio
async def test_live_llm_provider_smoke() -> None:
    settings = get_settings()
    if not settings.llm_configured:
        pytest.skip("Live LLM API key not configured (GENIE_LLM_API_KEY / LLM_API_KEY unset or placeholder).")

    provider = build_llm_provider(settings)
    chunks: list[str] = []
    async for ev in provider.stream_chat(
        messages=[ChatMessage(role="user", content="Reply with the single word READY.")],
        tools=[],
        temperature=0.0,
        max_tokens=256,
    ):
        if isinstance(ev, LLMTextDelta):
            chunks.append(ev.text)
    assert "".join(chunks).strip()
