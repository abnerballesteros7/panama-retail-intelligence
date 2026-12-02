"""Provider-neutral contracts used by the PRI AI orchestration layer.

Provider adapters translate these canonical structures to and from each
vendor SDK. They must not authenticate users, authorize data access, or
execute tools; those responsibilities remain in the PRI AI backend.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Mapping, Protocol, runtime_checkable


@dataclass(frozen=True)
class ProviderToolCall:
    """A normalized tool request returned by an AI provider."""

    name: str
    arguments: Any
    call_id: str | None = None


@dataclass(frozen=True)
class ProviderUsage:
    """Normalized token counters reported by a provider for one model request."""

    provider: str
    model: str
    prompt_tokens: int | None = None
    output_tokens: int | None = None
    cached_input_tokens: int | None = None
    reasoning_tokens: int | None = None
    tool_input_tokens: int | None = None
    total_tokens: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _reported_counter(metadata: Any, key: str) -> int | None:
    value = (
        metadata.get(key)
        if isinstance(metadata, Mapping)
        else getattr(metadata, key, None)
    )
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def normalize_usage_metadata(
    metadata: Any,
    *,
    provider: str,
    model: str,
) -> ProviderUsage | None:
    """Normalize SDK usage fields; missing or invalid counters remain unknown."""
    if metadata is None:
        return None
    counters = {
        "prompt_tokens": _reported_counter(metadata, "prompt_token_count"),
        "output_tokens": _reported_counter(metadata, "candidates_token_count"),
        "cached_input_tokens": _reported_counter(
            metadata, "cached_content_token_count"
        ),
        "reasoning_tokens": _reported_counter(metadata, "thoughts_token_count"),
        "tool_input_tokens": _reported_counter(metadata, "tool_use_prompt_token_count"),
        "total_tokens": _reported_counter(metadata, "total_token_count"),
    }
    if not any(value is not None for value in counters.values()):
        return None
    return ProviderUsage(provider=provider, model=model, **counters)


def summarize_usage(
    events: list[ProviderUsage],
    *,
    unknown_responses: int = 0,
    unknown_attempts: int = 0,
) -> dict[str, Any]:
    """Aggregate every provider round without treating missing usage as zero."""
    if not isinstance(events, list) or any(
        not isinstance(item, ProviderUsage) for item in events
    ):
        raise TypeError("events solo puede contener ProviderUsage.")
    for count in (unknown_responses, unknown_attempts):
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError("Los contadores desconocidos deben ser enteros no negativos.")
    request_count = len(events) + unknown_responses + unknown_attempts
    required = ("prompt_tokens", "output_tokens", "total_tokens")
    complete = all(
        all(getattr(event, field_name) is not None for field_name in required)
        for event in events
    )
    if request_count == 0:
        status = "unavailable"
    elif not events:
        status = "unknown"
    elif complete and unknown_responses == 0 and unknown_attempts == 0:
        status = "complete"
    else:
        status = "partial"
    fields = (
        "prompt_tokens", "output_tokens", "cached_input_tokens",
        "reasoning_tokens", "tool_input_tokens", "total_tokens",
    )
    totals = {}
    coverage = {}
    for field_name in fields:
        values = [
            getattr(event, field_name)
            for event in events
            if getattr(event, field_name) is not None
        ]
        totals[field_name] = sum(values) if values else None
        coverage[field_name] = {
            "reported_requests": len(values),
            "total_requests": request_count,
        }
    return {
        "status": status,
        "request_count": request_count,
        "reported_requests": len(events),
        "unknown_responses": unknown_responses,
        "unknown_attempts": unknown_attempts,
        **totals,
        "field_coverage": coverage,
        "events": [event.to_dict() for event in events],
        "usage_complete": status == "complete",
        # Charging remains disabled until a priced, persisted ledger exists.
        "billing_ready": False,
    }


@dataclass(frozen=True)
class ProviderResponse:
    """A normalized provider response.

    A response may contain user-facing text, tool calls, or both. The
    orchestrator is responsible for validating and executing every tool call.
    """

    text: str | None = None
    tool_calls: tuple[ProviderToolCall, ...] = field(default_factory=tuple)
    provider_state: Any = None
    usage: ProviderUsage | None = None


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
