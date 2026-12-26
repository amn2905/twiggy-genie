"""OpenAI-compatible streaming tool-calling LLM adapter (OpenAI, OpenRouter, etc.)."""

from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from collections.abc import AsyncIterator
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from typing import Any

import httpx

from app.llm.base import (
    ChatMessage,
    LLMDone,
    LLMProvider,
    LLMProviderError,
    LLMStreamEvent,
    LLMTextDelta,
    LLMToolCallReady,
    LLMUsageUpdate,
    TokenUsage,
    ToolCall,
    ToolDefinition,
)
from app.observability.logging import scrub_text

logger = logging.getLogger(__name__)

_NON_RETRYABLE_QUOTA_MARKERS = (
    "insufficient_quota",
    "credit_balance_exhausted",
    "billing_hard_limit_reached",
    "quota_exceeded",
)


def _parse_retry_after_seconds(header_val: str | None) -> float | None:
    if not header_val:
        return None
    raw = header_val.strip()
    try:
        secs = float(raw)
        return max(0.0, secs)
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (dt - datetime.now(timezone.utc)).total_seconds())
    except Exception:
        return None


def _is_quota_exhausted(body_text: str) -> bool:
    low = body_text.lower()
    return any(marker in low for marker in _NON_RETRYABLE_QUOTA_MARKERS)


class OpenAICompatibleProvider(LLMProvider):
    """Streams chat completions with native function calling over OpenAI-compatible HTTP."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
        max_retry_wait_seconds: float = 15.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.provider_name = "openai_compatible"
        self.model_name = model
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._max_retries = max(0, max_retries)
        self._max_retry_wait_seconds = max(0.1, max_retry_wait_seconds)
        self._external_client = http_client

    def _serialize_messages(self, messages: list[ChatMessage]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for msg in messages:
            if msg.role == "assistant" and msg.tool_calls:
                serialized_tcs: list[dict[str, Any]] = []
                for tc in msg.tool_calls:
                    entry: dict[str, Any] = {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.name, "arguments": tc.arguments_json},
                    }
                    # Preserve provider extensions (e.g., Gemini `extra_content.google.thought_signature`).
                    if tc.extra_content is not None:
                        entry["extra_content"] = tc.extra_content
                    serialized_tcs.append(entry)
                out.append(
                    {
                        "role": "assistant",
                        "content": msg.content or None,
                        "tool_calls": serialized_tcs,
                    }
                )
            elif msg.role == "tool":
                out.append(
                    {
                        "role": "tool",
                        "tool_call_id": msg.tool_call_id or "",
                        "name": msg.name or "",
                        "content": msg.content or "",
                    }
                )
            else:
                out.append({"role": msg.role, "content": msg.content or ""})
        return out

    def _serialize_tools(self, tools: list[ToolDefinition]) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters,
                },
            }
            for t in tools
        ]

    async def stream_chat(
        self,
        *,
        messages: list[ChatMessage],
        tools: list[ToolDefinition],
        temperature: float,
        max_tokens: int,
    ) -> AsyncIterator[LLMStreamEvent]:
        if not self._api_key or "replace_with" in self._api_key.lower() or "placeholder" in self._api_key.lower():
            raise LLMProviderError(
                "LLM_NOT_CONFIGURED",
                "LLM API key is not configured. Set GENIE_LLM_API_KEY (or LLM_API_KEY) in .env.",
            )
        if not self.model_name or not self.model_name.strip():
            raise LLMProviderError(
                "LLM_NOT_CONFIGURED",
                "LLM model ID is not configured. Set GENIE_LLM_MODEL (or LLM_MODEL) in .env.",
            )

        payload: dict[str, Any] = {
            "model": self.model_name,
            "messages": self._serialize_messages(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if tools:
            payload["tools"] = self._serialize_tools(tools)
            payload["tool_choice"] = "auto"

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        url = f"{self._base_url}/chat/completions"

        owned_client = self._external_client is None
        client = self._external_client or httpx.AsyncClient(timeout=self._timeout_seconds)
        tool_buffers: dict[int, dict[str, Any]] = {}
        finish_reason: str | None = None
        call_started = time.monotonic()
        emitted_any_event = False

        try:
            for attempt in range(self._max_retries + 1):
                remaining = self._timeout_seconds - (time.monotonic() - call_started)
                if remaining <= 0:
                    raise LLMProviderError(
                        "LLM_TIMEOUT",
                        "The AI model provider timed out. Please try again.",
                        retryable=True,
                    )

                retry_wait: float | None = None
                async with client.stream("POST", url, headers=headers, json=payload, timeout=remaining) as resp:
                    if resp.status_code == 429:
                        raw_body = await resp.aread()
                        body_text = scrub_text(raw_body.decode("utf-8", errors="replace"))
                        if _is_quota_exhausted(body_text):
                            raise LLMProviderError(
                                "LLM_QUOTA_EXHAUSTED",
                                "The AI model provider quota is exhausted. Check API billing or credits.",
                                retryable=False,
                            )
                        if attempt < self._max_retries and not emitted_any_event:
                            retry_after = _parse_retry_after_seconds(resp.headers.get("Retry-After"))
                            if retry_after is not None and retry_after > self._max_retry_wait_seconds:
                                logger.warning(
                                    "llm_rate_limit_fail_fast",
                                    extra={
                                        "extra_fields": {
                                            "provider": self.provider_name,
                                            "model": self.model_name,
                                            "status_code": 429,
                                            "retry_after_seconds": round(retry_after, 2),
                                            "max_retry_wait_seconds": self._max_retry_wait_seconds,
                                        }
                                    },
                                )
                                raise LLMProviderError(
                                    "LLM_RATE_LIMITED",
                                    f"The AI model provider is rate-limited (retry after ~{int(retry_after)}s). Please try again shortly.",
                                    retryable=True,
                                )
                            if retry_after is not None:
                                retry_wait = retry_after
                            else:
                                retry_wait = min(
                                    self._max_retry_wait_seconds,
                                    2.0 * (2**attempt) + random.uniform(0.0, 0.5),
                                )
                            remaining_after = self._timeout_seconds - (time.monotonic() - call_started)
                            if retry_wait >= remaining_after:
                                raise LLMProviderError(
                                    "LLM_RATE_LIMITED",
                                    "The AI model provider is currently rate-limited. Please try again shortly.",
                                    retryable=True,
                                )
                            logger.warning(
                                "llm_rate_limit_retry",
                                extra={
                                    "extra_fields": {
                                        "provider": self.provider_name,
                                        "model": self.model_name,
                                        "status_code": 429,
                                        "attempt": attempt + 1,
                                        "max_retries": self._max_retries,
                                        "wait_seconds": round(retry_wait, 2),
                                    }
                                },
                            )
                        else:
                            raise LLMProviderError(
                                "LLM_RATE_LIMITED",
                                "The AI model provider is currently rate-limited. Please try again shortly.",
                                retryable=True,
                            )
                    elif resp.status_code in {401, 403}:
                        raise LLMProviderError(
                            "LLM_AUTH_ERROR",
                            "AI provider authentication failed. Check server LLM configuration.",
                        )
                    elif resp.status_code == 404:
                        raise LLMProviderError(
                            "LLM_MODEL_NOT_FOUND",
                            f"Configured AI model '{self.model_name}' was not found or is unavailable for this account.",
                        )
                    elif resp.status_code >= 500:
                        raise LLMProviderError(
                            "LLM_PROVIDER_UNAVAILABLE",
                            "The AI model provider is temporarily unavailable.",
                            retryable=True,
                        )
                    elif resp.status_code >= 400:
                        raise LLMProviderError(
                            "LLM_BAD_REQUEST",
                            f"AI provider rejected the request (HTTP {resp.status_code}).",
                        )
                    else:
                        async for line in resp.aiter_lines():
                            if not line or not line.startswith("data:"):
                                continue
                            data_str = line[5:].strip()
                            if data_str == "[DONE]":
                                break
                            try:
                                chunk = json.loads(data_str)
                            except json.JSONDecodeError as exc:
                                raise LLMProviderError(
                                    "LLM_INVALID_RESPONSE",
                                    "Received malformed streaming response from AI provider.",
                                ) from exc

                            usage = chunk.get("usage")
                            if isinstance(usage, dict):
                                emitted_any_event = True
                                yield LLMUsageUpdate(
                                    TokenUsage(
                                        input_tokens=usage.get("prompt_tokens"),
                                        output_tokens=usage.get("completion_tokens"),
                                    )
                                )

                            choices = chunk.get("choices") or []
                            if not choices:
                                continue
                            choice = choices[0]
                            if choice.get("finish_reason"):
                                finish_reason = str(choice["finish_reason"])
                            delta = choice.get("delta") or {}

                            content = delta.get("content")
                            if isinstance(content, str) and content:
                                emitted_any_event = True
                                yield LLMTextDelta(text=content)

                            for tc_delta in delta.get("tool_calls") or []:
                                emitted_any_event = True
                                idx = int(tc_delta.get("index", 0))
                                buf = tool_buffers.setdefault(
                                    idx,
                                    {"id": "", "name": "", "arguments": "", "extra_content": None},
                                )
                                if tc_delta.get("id"):
                                    buf["id"] = str(tc_delta["id"])
                                fn = tc_delta.get("function") or {}
                                if fn.get("name"):
                                    buf["name"] += str(fn["name"])
                                if fn.get("arguments"):
                                    buf["arguments"] += str(fn["arguments"])
                                if isinstance(tc_delta.get("extra_content"), dict):
                                    buf["extra_content"] = tc_delta["extra_content"]
                        break

                if retry_wait is not None:
                    await asyncio.sleep(retry_wait)
        except httpx.TimeoutException as exc:
            raise LLMProviderError(
                "LLM_TIMEOUT",
                "The AI model provider timed out. Please try again.",
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise LLMProviderError(
                "LLM_PROVIDER_UNAVAILABLE",
                "Unable to reach the AI model provider.",
                retryable=True,
            ) from exc
        finally:
            if owned_client:
                await client.aclose()

        for idx in sorted(tool_buffers.keys()):
            buf = tool_buffers[idx]
            if buf["name"]:
                yield LLMToolCallReady(
                    ToolCall(
                        id=buf["id"] or f"call_{idx}",
                        name=buf["name"],
                        arguments_json=buf["arguments"] or "{}",
                        extra_content=buf["extra_content"],
                    )
                )

        yield LLMDone(finish_reason=finish_reason)
