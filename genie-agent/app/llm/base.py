"""Common provider-independent LLM interfaces and streaming event types."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments_json: str
    extra_content: dict[str, Any] | None = None


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class LLMTextDelta:
    text: str


@dataclass(frozen=True)
class LLMToolCallReady:
    tool_call: ToolCall


@dataclass(frozen=True)
class LLMUsageUpdate:
    usage: TokenUsage


@dataclass(frozen=True)
class LLMDone:
    finish_reason: str | None = None


LLMStreamEvent = LLMTextDelta | LLMToolCallReady | LLMUsageUpdate | LLMDone


class LLMProviderError(Exception):
    """Safe provider error categorized without leaking credentials."""

    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


@dataclass
class ChatMessage:
    role: str
    content: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None


class LLMProvider(ABC):
    """Abstract base for all LLM provider adapters (OpenAI-compatible, Gemini, Anthropic)."""

    provider_name: str
    model_name: str

    @abstractmethod
    async def stream_chat(
        self,
        *,
        messages: list[ChatMessage],
        tools: list[ToolDefinition],
        temperature: float,
        max_tokens: int,
    ) -> AsyncIterator[LLMStreamEvent]:
        """Stream text deltas, tool calls, and token usage events."""
        raise NotImplementedError
