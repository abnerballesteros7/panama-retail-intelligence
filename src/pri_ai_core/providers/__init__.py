"""Provider adapters, contracts, and central selector for PRI AI."""

from .gemini import GeminiProvider
from .base import (
    AIProvider,
    ProviderError,
    ProviderRequest,
    ProviderResponse,
    ProviderToolCall,
    ProviderUsage,
    normalize_usage_metadata,
    summarize_usage,
)
from .registry import (
    available_providers,
    create_provider,
    normalize_provider_name,
    resolve_provider_settings,
)

__all__ = [
    "AIProvider",
    "GeminiProvider",
    "ProviderError",
    "ProviderRequest",
    "ProviderResponse",
    "ProviderToolCall",
    "ProviderUsage",
    "normalize_usage_metadata",
    "summarize_usage",
    "available_providers",
    "create_provider",
    "normalize_provider_name",
    "resolve_provider_settings",
]
