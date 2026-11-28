"""Provider-neutral contracts used by the PRI AI orchestration layer.

Provider adapters translate these canonical structures to and from each
vendor SDK. They must not authenticate users, authorize data access, or
execute tools; those responsibilities remain in the PRI AI backend.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class ProviderToolCall:
    """A normalized tool request returned by an AI provider."""

    name: str
    arguments: Any
    call_id: str | None = None


@dataclass(frozen=True)
class ProviderResponse:
    """A normalized provider response.

    A response may contain user-facing text, tool calls, or both. The
    orchestrator is responsible for validating and executing every tool call.
    """

    text: str | None = None
    tool_calls: tuple[ProviderToolCall, ...] = field(default_factory=tuple)
    provider_state: Any = None


@dataclass(frozen=True)
class ProviderRequest:
    """Canonical request shared by all provider adapters.

    Messages use the roles system, user, assistant, and tool. Tool definitions
    use a provider-neutral function schema:
    {"type": "function", "function": {"name": ..., "description": ...,
    "parameters": <JSON Schema object>}}.
    """

    system_instruction: str
    messages: tuple[dict[str, Any], ...]
    tools: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    temperature: float = 0.2
    max_output_tokens: int = 850
    provider_state: Any = None


class ProviderError(RuntimeError):
    """Normalized provider failure with an optional HTTP/status code."""

    def __init__(self, message: str, status_code: int | str | None = None):
        super().__init__(message)
        self.status_code = status_code


@runtime_checkable
class AIProvider(Protocol):
    """Contract every PRI AI provider adapter must implement."""

    provider_name: str

    def generate(self, request: ProviderRequest) -> ProviderResponse:
        """Generate a response without executing requested tools."""
        ...
