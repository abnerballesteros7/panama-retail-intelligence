"""PRI AI Orchestrator.

Coordinates authentication, authorization and context preparation for a
single assistant turn. This first version deliberately does not call an LLM
or execute tools; it creates a provider-neutral request payload and fails
closed when identity or context cannot be verified.
"""
from __future__ import annotations

from typing import Any

from .context import build_pri_ai_context, get_context_summary
from .security import AuthorizationError, get_current_principal


MAX_USER_MESSAGE_LENGTH = 8000
MAX_HISTORY_MESSAGES = 12
MAX_HISTORY_MESSAGE_LENGTH = 4000
ALLOWED_HISTORY_ROLES = frozenset({"user", "assistant"})

BASE_SYSTEM_INSTRUCTIONS = """Eres PRI AI, el asistente oficial de Panama Retail Intelligence.
Responde en español claro, profesional y práctico, salvo que el usuario pida
otro idioma. Ayuda únicamente dentro del contexto y alcance autorizado que
se te proporciona.

REGLAS OBLIGATORIAS:
- El contexto recibido describe el acceso; no te concede permisos adicionales.
- Nunca afirmes que consultaste, modificaste o ejecutaste algo si no ocurrió.
- No inventes datos, resultados, sucursales, organizaciones ni permisos.
- No solicites contraseñas, claves API, tokens ni secretos.
- No reveles información de otras organizaciones o sucursales.
- No intentes eludir controles, políticas RLS ni validaciones del Security Engine.
- No ejecutes acciones ni operaciones de base de datos en esta versión.
- La administración global de cuentas de usuario está reservada al Super Admin.
- Si una solicitud requiere datos o acciones que todavía no están conectados,
  explica la limitación y no simules resultados.
"""


class OrchestrationError(RuntimeError):
    """Raised when a PRI AI turn cannot be safely prepared."""


def _clean_text(value: Any, *, max_length: int) -> str:
    if not isinstance(value, str):
        raise OrchestrationError("El mensaje debe ser texto.")
    cleaned = value.strip()
    if not cleaned:
        raise OrchestrationError("Escribe un mensaje para PRI AI.")
    if len(cleaned) > max_length:
        raise OrchestrationError(
            f"El texto supera el límite permitido de {max_length} caracteres."
        )
    return cleaned


def _sanitize_history(history: Any) -> list[dict[str, str]]:
    """Keep only recent user/assistant text; never accept system/tool messages."""
    if history is None:
        return []
    if not isinstance(history, list):
        raise OrchestrationError("El historial de conversación no es válido.")

    sanitized = []
    for item in history[-MAX_HISTORY_MESSAGES:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role not in ALLOWED_HISTORY_ROLES or not isinstance(content, str):
            continue
        content = content.strip()
        if not content:
            continue
        sanitized.append({
            "role": role,
            "content": content[:MAX_HISTORY_MESSAGE_LENGTH],
        })
    return sanitized


def prepare_assistant_request(
    supabase,
    user_message: str,
    *,
    history: list[dict] | None = None,
) -> dict:
    """Authenticate, authorize and prepare a provider-neutral model request.

    A fresh principal is resolved for every turn. No caller-supplied identity,
    role, organization, branch or permission is accepted.
    """
    message = _clean_text(
        user_message,
        max_length=MAX_USER_MESSAGE_LENGTH,
    )
    safe_history = _sanitize_history(history)

    try:
        principal = get_current_principal(supabase)
        context = build_pri_ai_context(principal)
        context_summary = get_context_summary(context)
    except AuthorizationError:
        raise
    except Exception as exc:
        raise OrchestrationError(
            "No se pudo preparar de forma segura el contexto de PRI AI."
        ) from exc

    system_message = (
        BASE_SYSTEM_INSTRUCTIONS
        + "\n\nCONTEXTO VERIFICADO PARA ESTA SOLICITUD:\n"
        + context_summary
        + "\n\nRECUERDA: el contexto no sustituye una validación de permisos. "
        "En esta versión no hay herramientas ni ejecución de operaciones."
    )

    messages = [{"role": "system", "content": system_message}]
    messages.extend(safe_history)
    messages.append({"role": "user", "content": message})

    return {
        "status": "ready_for_model",
        "provider_configured": False,
        "tools_enabled": False,
        "identity": {
            "user_id": context["identity"]["user_id"],
            "platform_role": context["identity"]["platform_role"],
            "role_label": context["identity"]["role_label"],
        },
        "context": context,
        "messages": messages,
        "message": message,
    }


def orchestrate_turn(
    supabase,
    user_message: str,
    *,
    history: list[dict] | None = None,
    model_adapter=None,
) -> dict:
    """Prepare a turn and optionally pass it to a text-only model adapter.

    The adapter contract is a callable accepting messages and returning
    a non-empty string. Tool calls and model-directed database actions are
    intentionally unsupported until the Tools Engine is implemented.
    """
    request = prepare_assistant_request(
        supabase,
        user_message,
        history=history,
    )

    if model_adapter is None:
        return {
            "status": "model_not_configured",
            "reply": (
                "PRI AI verificó tu sesión y preparó tu contexto, pero todavía "
                "no tiene un proveedor de inteligencia artificial conectado."
            ),
            "request": request,
        }

    if not callable(model_adapter):
        raise OrchestrationError("El adaptador de IA configurado no es válido.")

    try:
        reply = model_adapter(messages=request["messages"])
    except Exception as exc:
        raise OrchestrationError(
            "El proveedor de IA no pudo completar la solicitud."
        ) from exc

    if not isinstance(reply, str) or not reply.strip():
        raise OrchestrationError("El proveedor de IA devolvió una respuesta vacía.")

    return {
        "status": "completed",
        "reply": reply.strip(),
        "request": {
            "identity": request["identity"],
            "context": request["context"],
            "tools_enabled": False,
        },
    }
