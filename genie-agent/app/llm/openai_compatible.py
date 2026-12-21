"""OpenAI-compatible streaming tool-calling LLM adapter (OpenAI, OpenRouter, etc.)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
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


class OpenAICompatibleProvider(LLMProvider):
    """Streams chat completions with native function calling over OpenAI-compatible HTTP."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: float = 60.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.provider_name = "openai_compatible"
        self.model_name = model
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._external_client = http_client

    def _serialize_messages(self, messages: list[ChatMessage]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for msg in messages:
            if msg.role == "assistant" and msg.tool_calls:
                out.append(
                    {
                        "role": "assistant",
                        "content": msg.content or None,
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {"name": tc.name, "arguments": tc.arguments_json},
                            }
                            for tc in msg.tool_calls
                        ],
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
        if not self._api_key or "replace_with" in self._api_key.lower():
            raise LLMProviderError(
                "LLM_NOT_CONFIGURED",
                "LLM API key is not configured. Set GENIE_LLM_API_KEY in .env.",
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
        tool_buffers: dict[int, dict[str, str]] = {}
        finish_reason: str | None = None

        try:
            async with client.stream("POST", url, headers=headers, json=payload, timeout=self._timeout_seconds) as resp:
                if resp.status_code == 429:
                    raise LLMProviderError(
                        "LLM_RATE_LIMITED",
                        "The AI model provider is currently rate-limited. Please try again shortly.",
                        retryable=True,
                    )
                if resp.status_code in {401, 403}:
                    raise LLMProviderError(
                        "LLM_AUTH_ERROR",
                        "AI provider authentication failed. Check server LLM configuration.",
                    )
                if resp.status_code >= 500:
                    raise LLMProviderError(
                        "LLM_PROVIDER_UNAVAILABLE",
                        "The AI model provider is temporarily unavailable.",
                        retryable=True,
                    )
                if resp.status_code >= 400:
                    raise LLMProviderError(
                        "LLM_BAD_REQUEST",
                        f"AI provider rejected the request (HTTP {resp.status_code}).",
                    )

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
                        yield LLMTextDelta(text=content)

                    for tc_delta in delta.get("tool_calls") or []:
                        idx = int(tc_delta.get("index", 0))
                        buf = tool_buffers.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                        if tc_delta.get("id"):
                            buf["id"] = str(tc_delta["id"])
                        fn = tc_delta.get("function") or {}
                        if fn.get("name"):
                            buf["name"] += str(fn["name"])
                        if fn.get("arguments"):
                            buf["arguments"] += str(fn["arguments"])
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
                    )
                )

        yield LLMDone(finish_reason=finish_reason)
