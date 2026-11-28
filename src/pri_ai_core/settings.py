"""Persistent global model configuration for PRI AI."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .security import AuthorizationError, require_super_admin


AVAILABLE_GEMINI_MODELS = (
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
)

GEMINI_MODEL_LABELS = {
    "gemini-3.8-flash": "Gemini 3.8 Flash",
    "gemini-3.5-flash-lite": "Gemini 3.5 Flash Lite",
}


class PriAISettingsError(RuntimeError):
    """Raised when the persisted global PRI AI configuration is unavailable."""


def _validate_model(model: Any) -> str:
    if not isinstance(model, str) or model not in AVAILABLE_GEMINI_MODELS:
        raise PriAISettingsError(
            "El modelo solicitado no está habilitado en la configuración de PRI AI."
        )
    return model


def get_global_model_settings(supabase) -> dict[str, str]:
    """Read the single global model row through the authenticated Supabase client."""
    try:
        response = (
            supabase.table("pri_ai_settings")
            .select("model")
            .eq("id", 1)
            .single()
            .execute()
        )
        data = getattr(response, "data", None)
        if not isinstance(data, Mapping):
            raise ValueError("Missing global settings row")
        model = _validate_model(data.get("model"))
        return {"model": model}
    except PriAISettingsError:
        raise
    except Exception as exc:
        raise PriAISettingsError(
            "No se pudo leer la configuración global de PRI AI. "
            "Verifica que la migración de configuración esté aplicada en Supabase."
        ) from exc


def set_global_model(supabase, principal: dict, model: str) -> None:
    """Update the global model; require Super Admin in code and again through RLS."""
    require_super_admin(principal)
    selected_model = _validate_model(model)
    user_id = principal.get("user_id")
    if not isinstance(user_id, str) or not user_id.strip():
        raise AuthorizationError("No se pudo verificar la identidad del Super Admin.")

    try:
        response = (
            supabase.table("pri_ai_settings")
            .update({
                "model": selected_model,
                "updated_by": user_id,
                "updated_at": "now()",
            })
            .eq("id", 1)
            .execute()
        )
        data = getattr(response, "data", None)
        if not isinstance(data, list) or not data:
            raise ValueError("No settings row was updated")
    except (AuthorizationError, PriAISettingsError):
        raise
    except Exception as exc:
        raise PriAISettingsError(
            "No se pudo guardar el modelo global. La base de datos rechazó el cambio "
            "o la configuración todavía no está instalada."
        ) from exc
