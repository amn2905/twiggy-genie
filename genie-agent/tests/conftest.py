"""Shared test helpers and deterministic fake LLM provider for Genie Agent tests."""

from __future__ import annotations

import base64
import json
import os
from collections.abc import AsyncIterator, Callable
from typing import Any

from app.conversations.crypto import ConfirmationCipher
from app.llm.base import (
    ChatMessage,
    LLMDone,
    LLMProvider,
    LLMStreamEvent,
    LLMTextDelta,
    LLMToolCallReady,
    LLMUsageUpdate,
    TokenUsage,
    ToolCall,
    ToolDefinition,
)


def make_test_fernet_key() -> str:
    return base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")


def make_test_cipher() -> ConfirmationCipher:
    return ConfirmationCipher(make_test_fernet_key())


def parse_sse_events(body_text: str) -> list[tuple[str, dict[str, Any]]]:
    """Parse SSE text/event-stream frames into `(event_name, json_data)` pairs."""
    events: list[tuple[str, dict[str, Any]]] = []
    cur_event: str | None = None
    cur_data_lines: list[str] = []

    for raw_line in body_text.splitlines():
        line = raw_line.rstrip("\r")
        if not line:
            if cur_event and cur_data_lines:
                payload = json.loads("\n".join(cur_data_lines))
                events.append((cur_event, payload))
            cur_event = None
            cur_data_lines = []
            continue
        if line.startswith(":"):
            continue
        if line.startswith("event:"):
            cur_event = line[len("event:") :].strip()
        elif line.startswith("data:"):
            cur_data_lines.append(line[len("data:") :].strip())

    if cur_event and cur_data_lines:
        events.append((cur_event, json.loads("\n".join(cur_data_lines))))
    return events


ScriptStep = list[LLMStreamEvent] | Exception | Callable[[list[ChatMessage], list[ToolDefinition]], list[LLMStreamEvent]]


class ScriptedLLMProvider(LLMProvider):
    """Deterministic fake LLM capturing every prompt/tool schema sent to the model."""

    def __init__(self, steps: list[ScriptStep] | None = None) -> None:
        self.provider_name = "scripted_test"
        self.model_name = "scripted-v1"
        self._steps: list[ScriptStep] = list(steps or [])
        self.calls: list[tuple[list[ChatMessage], list[ToolDefinition]]] = []

    def push(self, *steps: ScriptStep) -> None:
        self._steps.extend(steps)

    async def stream_chat(
        self,
        *,
        messages: list[ChatMessage],
        tools: list[ToolDefinition],
        temperature: float,
        max_tokens: int,
    ) -> AsyncIterator[LLMStreamEvent]:
        self.calls.append((list(messages), list(tools)))
        if not self._steps:
            yield LLMTextDelta(text="Done.")
            yield LLMDone(finish_reason="stop")
            return
        step = self._steps.pop(0)
        if isinstance(step, Exception):
            raise step
        events = step(messages, tools) if callable(step) else step
        for ev in events:
            yield ev


def text_step(text: str, *, input_tokens: int = 120, output_tokens: int = 40) -> list[LLMStreamEvent]:
    return [
        LLMTextDelta(text=text),
        LLMUsageUpdate(TokenUsage(input_tokens=input_tokens, output_tokens=output_tokens)),
        LLMDone(finish_reason="stop"),
    ]


def tool_step(
    tool_name: str,
    arguments: dict[str, Any],
    *,
    call_id: str = "call_1",
    input_tokens: int = 100,
    output_tokens: int = 25,
) -> list[LLMStreamEvent]:
    return [
        LLMToolCallReady(
            ToolCall(id=call_id, name=tool_name, arguments_json=json.dumps(arguments))
        ),
        LLMUsageUpdate(TokenUsage(input_tokens=input_tokens, output_tokens=output_tokens)),
        LLMDone(finish_reason="tool_calls"),
    ]
