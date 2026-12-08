"""Persistent floating PRI AI assistant for authenticated application routes.

The launcher is only a UI entry point. Identity, tenant scope, tools and
permissions are resolved again by the existing PRI AI Security Engine.
"""
from __future__ import annotations

import streamlit as st

from src.pri_ai import (
    _obtener_contexto_autorizado,
    _obtener_qwen_settings,
    _obtener_allowed_organization_ids,
    _obtener_cloudflare_dpa_reviewed,
    _obtener_pri_ai_provider,
)
from src.pri_ai_core.orchestrator import OrchestrationError, run_cognitive_turn
from src.pri_ai_core.security import AuthorizationError, get_current_principal
from src.pri_ai_core.consent import (
    PriAIConsentError,
    get_organization_processing_consents,
)
from src.pri_ai_core.settings import PriAISettingsError, get_global_model_settings
from src.pri_voice_component import render_voice_controls
from src.supabase_client import get_supabase_client


MAX_FLOATING_HISTORY = 16


def _history_state_key(user_id: str) -> str:
    """Return a session key scoped to the authenticated principal."""
    return f"pri_floating_history_{user_id}"


def _safe_history(history: object) -> list[dict[str, str]]:
    """Keep only bounded user/assistant messages for the current session."""
    if not isinstance(history, list):
        return []
    safe = []
    for item in history[-MAX_FLOATING_HISTORY:]:
        if not isinstance(item, dict) or item.get("role") not in {"user", "assistant"}:
            continue
        content = item.get("content")
        if isinstance(content, str) and content.strip():
            safe.append({"role": item["role"], "content": content.strip()[:2000]})
    return safe


def _render_floating_panel(supabase, context: dict, module_context: str | None) -> None:
    user_id = str(context["user_id"])
    history_key = _history_state_key(user_id)
    history = _safe_history(st.session_state.get(history_key, []))
    api_key, base_url = _obtener_qwen_settings()
    try:
        model = get_global_model_settings(supabase)["model"]
    except PriAISettingsError:
        st.warning("PRI Intelligence está pausado porque no se pudo leer el modelo global autorizado.")
        return
    provider_name = _obtener_pri_ai_provider()

    try:
        principal = get_current_principal(supabase)
        consents = get_organization_processing_consents(supabase, principal)
    except (AuthorizationError, PriAIConsentError):
        st.warning("PRI AI está pausado: no se pudo verificar el consentimiento de tu organización.")
        return
    allowed = _obtener_allowed_organization_ids()
    approved_organization_ids = sorted(
        organization_id for organization_id in consents
        if organization_id in allowed
    )
    if not _obtener_cloudflare_dpa_reviewed():
        st.info("PRI AI permanece pausado hasta completar la revisión de los términos de tratamiento de datos de Cloudflare.")
        return
    if not approved_organization_ids:
        st.info("El Owner debe autorizar PRI AI para Grupo David desde el módulo PRI AI antes de usar el asistente.")
        return

    if module_context:
        st.caption(f"Módulo actual: {module_context} · contexto informativo, no autorización")

    if not api_key or not base_url:
        st.warning(
            "PRI Intelligence está pausado. Falta configurar QWEN_API_KEY o "
            "QWEN_BASE_URL. No se consultarán datos ni se generarán respuestas simuladas."
        )
        return

    latest_assistant_text = next(
        (
            item["content"]
            for item in reversed(history)
            if item.get("role") == "assistant"
        ),
        "",
    )
    voice_event = render_voice_controls(
        assistant_text=latest_assistant_text,
        language="es-PA",
        key="pri_floating_voice_controls",
    )
    if voice_event and voice_event.get("action") == "transcript":
        event_id = voice_event.get("event_id")
        event_key = f"pri_floating_voice_event_{user_id}"
        if event_id and st.session_state.get(event_key) != event_id:
            st.session_state[event_key] = event_id
            st.session_state["pri_floating_prompt"] = voice_event["transcript"]
            st.rerun()

    for message in history[-8:]:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    with st.form("pri_floating_assistant_form", clear_on_submit=True):
        prompt = st.text_area(
            "Mensaje",
            placeholder="Pregúntale algo a PRI…",
            max_chars=8000,
            height=82,
            label_visibility="collapsed",
            key="pri_floating_prompt",
        )
        submitted = st.form_submit_button(
            "Enviar a PRI AI",
            use_container_width=True,
        )

    if not submitted:
        return
    prompt = str(prompt or "").strip()
    if not prompt:
        st.info("Escribe una pregunta para continuar.")
        return

    history.append({"role": "user", "content": prompt})
    try:
        result = run_cognitive_turn(
            supabase=supabase,
            user_message=prompt,
            history=history[-13:-1],
            api_key=api_key,
            model=model,
            base_url=base_url,
            provider_name=provider_name,
            module_context=module_context,
            approved_organization_ids=approved_organization_ids,
        )
        reply = str(result.get("reply") or "No se recibió una respuesta.")
        timings = result.get("timings_ms") or {}
        total = timings.get("total")
        if isinstance(total, (int, float)):
            reply += f"\n\n_Generada en {total / 1000:.1f} s._"
    except (AuthorizationError, PermissionError):
        reply = "Tu sesión o tus permisos cambiaron. Actualiza la página e inicia sesión nuevamente."
    except (OrchestrationError, PriAIConsentError) as error:
        reply = str(error)
    except Exception:
        reply = "Ocurrió un error inesperado. No se confirmó ninguna operación de escritura."

    history.append({"role": "assistant", "content": reply})
    st.session_state[history_key] = history[-MAX_FLOATING_HISTORY:]
    st.rerun()


def mostrar_asistente_flotante(
    supabase=None,
    *,
    module_context: str | None = None,
) -> None:
    """Render one authenticated floating launcher on every protected route."""
    if supabase is None:
        supabase = get_supabase_client()

    try:
        context = _obtener_contexto_autorizado(supabase)
    except (AuthorizationError, PermissionError):
        return
    except Exception:
        # Fail closed: never render an assistant without verified identity.
        return

    user_id = str(context.get("user_id") or "")
    if not user_id:
        return

    owner_key = "pri_floating_assistant_owner"
    previous_user_id = st.session_state.get(owner_key)
    if previous_user_id != user_id:
        if previous_user_id:
            st.session_state.pop(_history_state_key(str(previous_user_id)), None)
        st.session_state[owner_key] = user_id
        st.session_state["pri_floating_assistant_open"] = False
        st.session_state[_history_state_key(user_id)] = []

    st.markdown(
        """
        <style>
        .st-key-pri-floating-launcher {
            position: fixed; right: 22px; bottom: 22px; z-index: 9998;
            width: 64px; min-width: 64px;
        }
        .st-key-pri-floating-launcher button {
            width: 58px; height: 58px; min-height: 58px;
            border-radius: 50%; border: 1px solid rgba(110,235,220,.75);
            color: #06252b; font-size: 25px; font-weight: 800;
            background: radial-gradient(circle at 35% 25%, #a5fff0, #55c5b4 48%, #278fb0);
            box-shadow: 0 0 0 5px rgba(85,197,180,.12), 0 8px 28px rgba(0,0,0,.42);
            animation: pri-orb-breathe 3.2s ease-in-out infinite;
        }
        .st-key-pri-floating-launcher button:hover {
            border-color: #d2fff8; color: #031e25;
            box-shadow: 0 0 0 8px rgba(85,197,180,.16), 0 10px 34px rgba(0,0,0,.48);
        }
        .st-key-pri-floating-panel {
            position: fixed; right: 22px; bottom: 94px; z-index: 9997;
            width: min(410px, calc(100vw - 32px)); max-height: min(72vh, 680px);
            overflow-y: auto; padding: 16px;
            border: 1px solid rgba(85,197,180,.34); border-radius: 20px;
            background: rgba(8,20,35,.98);
            box-shadow: 0 18px 58px rgba(0,0,0,.52);
            backdrop-filter: blur(18px);
        }
        @keyframes pri-orb-breathe {
            0%, 100% { transform: translateY(0) scale(1); }
            50% { transform: translateY(-3px) scale(1.035); }
        }
        @media (max-width: 640px) {
            .st-key-pri-floating-launcher { right: 14px; bottom: 14px; }
            .st-key-pri-floating-panel { right: 10px; bottom: 84px; width: calc(100vw - 20px); }
        }
        @media (prefers-reduced-motion: reduce) {
            .st-key-pri-floating-launcher button { animation: none; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    with st.container(key="pri-floating-launcher"):
        if st.button(
            "✦",
            key="pri_floating_assistant_toggle",
            help="Abrir PRI Intelligence",
            type="primary",
        ):
            st.session_state["pri_floating_assistant_open"] = not st.session_state.get(
                "pri_floating_assistant_open", False
            )

    if st.session_state.get("pri_floating_assistant_open"):
        with st.container(key="pri-floating-panel"):
            heading, close = st.columns([5, 1])
            with heading:
                st.markdown("**PRI Intelligence**")
                st.caption("Asistente inteligente · sesión protegida")
            with close:
                if st.button("✕", key="pri_floating_assistant_close"):
                    st.session_state["pri_floating_assistant_open"] = False
                    st.rerun()
            _render_floating_panel(supabase, context, module_context)
