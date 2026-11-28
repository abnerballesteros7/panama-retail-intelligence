"""Central provider registry and selector for PRI AI.

The registry is deliberately code-owned: runtime configuration may select only
an adapter that has been explicitly registered by the application.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from .base import AIProvider, ProviderError
from .gemini import GeminiProvider

ProviderFactory = Callable[..., AIProvider]

_PROVIDER_FACTORIES: dict[str, ProviderFactory] = {
    "gemini": GeminiProvider,
}


def normalize_provider_name(value: Any, *, default: str = "gemini") -> str:
    """Normalize a provider setting and reject malformed values."""
    if value is None or (isinstance(value, str) and not value.strip()):
        value = default
    if not isinstance(value, str):
        raise ProviderError("La configuración del proveedor PRI AI no es válida.")
    name = value.strip().lower()
    if not name or len(name) > 40 or not name.replace("-", "").isalnum():
        raise ProviderError("La configuración del proveedor PRI AI no es válida.")
    return name


def available_providers() -> tuple[str, ...]:
    """Return the immutable, code-registered provider names."""
    return tuple(sorted(_PROVIDER_FACTORIES))


def create_provider(provider_name: str, **credentials: Any) -> AIProvider:
    """Create only an explicitly registered provider adapter."""
    name = normalize_provider_name(provider_name)
    factory = _PROVIDER_FACTORIES.get(name)
    if factory is None:
        available = ", ".join(available_providers()) or "ninguno"
        raise ProviderError(
            f"El proveedor '{name}' no está instalado en PRI AI. "
            f"Proveedores disponibles: {available}."
        )
    provider = factory(**credentials)
    if not isinstance(provider, AIProvider):
        raise ProviderError(
            f"El adaptador registrado para '{name}' no cumple el contrato AIProvider."
        )
    return provider


def resolve_provider_settings(
    settings: Mapping[str, Any] | None,
) -> dict[str, str]:
    """Resolve the selected provider without accepting dynamic import paths.

    Gemini remains the default. Additional adapters must be implemented,
    tested, and explicitly added to the code-owned registry before selection.
    """
    values = settings or {}
    if not isinstance(values, Mapping):
        raise ProviderError("La configuración de proveedores PRI AI no es válida.")
    return {"provider": normalize_provider_name(values.get("PRI_AI_PROVIDER"))}
