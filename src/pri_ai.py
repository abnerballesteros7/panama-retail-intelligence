"""Shared PRI AI workspace for all platform roles."""
import streamlit as st
import time
import threading

from src.pri_ai_core.orchestrator import OrchestrationError, orchestrate_turn
from src.pri_ai_core.security import AuthorizationError


@st.cache_resource
def _get_gemini_quota_guard():
    """Shared in-process circuit breaker for the project-wide Gemini quota."""
    return {
        "lock": threading.Lock(),
        "blocked_until": 0.0,
        "consecutive_429": 0,
    }


def _gemini_quota_wait_seconds():
    guard = _get_gemini_quota_guard()
    with guard["lock"]:
        return max(0, int(guard["blocked_until"] - time.time()))


def _register_gemini_quota_error():
    """Back off all sessions after 429; project quota is shared by API keys."""
    guard = _get_gemini_quota_guard()
    with guard["lock"]:
        guard["consecutive_429"] += 1
        delays = (300, 900, 1800, 3600)
        index = min(guard["consecutive_429"] - 1, len(delays) - 1)
        delay = delays[index]
        guard["blocked_until"] = time.time() + delay
        return delay


def _clear_gemini_quota_guard():
    guard = _get_gemini_quota_guard()
    with guard["lock"]:
        guard["blocked_until"] = 0.0
        guard["consecutive_429"] = 0


def _obtener_perfil_actual(supabase):
    """Lee de nuevo el perfil usando la sesión autenticada y RLS."""
    user = st.session_state.get("user") or {}
    profile = st.session_state.get("profile") or {}
    user_id = user.get("id") or profile.get("id")

    if not user_id:
        raise PermissionError("No se encontró una sesión de usuario válida.")

    respuesta = (
        supabase.table("profiles")
        .select("id, full_name, role, is_active")
        .eq("id", str(user_id))
        .single()
        .execute()
    )
    actual = respuesta.data or {}

    if not actual or not actual.get("is_active"):
        raise PermissionError("La cuenta no está activa o no tiene acceso.")

    return str(user_id), actual


def _obtener_contexto_autorizado(supabase):
    """
    Construye el contexto visible con el cliente autenticado.
    Todas las consultas quedan sujetas a RLS; nunca usa service_role.
    """
    user_id, profile = _obtener_perfil_actual(supabase)
    platform_role = str(profile.get("role") or "").strip().lower()

    if platform_role == "super_admin":
        organizaciones = (
            supabase.table("organizations")
            .select("id, name, is_active")
            .order("id")
            .execute()
            .data or []
        )
        sucursales = (
            supabase.table("Supermarkets")
            .select("id, name, organization_id, is_active")
            .order("id")
            .execute()
            .data or []
        )
        return {
            "user_id": user_id,
            "name": profile.get("full_name") or "Super Admin",
            "platform_role": platform_role,
            "organizations": organizaciones,
            "branches": sucursales,
            "permissions_by_branch": {},
            "is_super_admin": True,
        }

    memberships = (
        supabase.table("organization_members")
        .select("organization_id, role_id")
        .eq("user_id", user_id)
        .eq("is_active", True)
        .execute()
        .data or []
    )

    if not memberships:
        raise PermissionError("No tienes una membresía activa en PRI.")

    role_ids = sorted({
        row.get("role_id") for row in memberships if row.get("role_id") is not None
    })
    organization_ids = sorted({
        row.get("organization_id") for row in memberships
        if row.get("organization_id") is not None
    })

    if not role_ids or not organization_ids:
        raise PermissionError("No se pudo determinar tu rol dentro de PRI.")

    roles = (
        supabase.table("roles")
        .select("id, organization_id, name, slug")
        .in_("id", role_ids)
        .execute()
        .data or []
    )
    role_by_id = {row["id"]: row for row in roles}

    organizations = (
        supabase.table("organizations")
        .select("id, name, is_active")
        .in_("id", organization_ids)
        .execute()
        .data or []
    )
    branches = (
        supabase.table("Supermarkets")
        .select("id, name, organization_id, is_active")
        .eq("is_active", True)
        .in_("organization_id", organization_ids)
        .execute()
        .data or []
    )

    role_permissions = (
        supabase.table("role_permissions")
        .select("role_id, permission_id")
        .in_("role_id", role_ids)
        .execute()
        .data or []
    )
    permission_ids = sorted({
        row.get("permission_id") for row in role_permissions
        if row.get("permission_id") is not None
    })

    permissions = []
    if permission_ids:
        permissions = (
            supabase.table("permissions")
            .select("id, permission_key")
            .in_("id", permission_ids)
            .execute()
            .data or []
        )

    permission_key_by_id = {
        row["id"]: row["permission_key"] for row in permissions
    }
    keys_by_role = {}
    for row in role_permissions:
        key = permission_key_by_id.get(row.get("permission_id"))
        if key:
            keys_by_role.setdefault(row.get("role_id"), set()).add(key)

    role_by_org = {
        row.get("organization_id"): role_by_id.get(row.get("role_id"))
        for row in memberships
    }

    permissions_by_branch = {}
    for branch in branches:
        role = role_by_org.get(branch.get("organization_id"))
        permissions_by_branch[str(branch.get("id"))] = sorted(
            keys_by_role.get(role.get("id"), set()) if role else set()
        )

    return {
        "user_id": user_id,
        "name": profile.get("full_name") or "Usuario PRI",
        "platform_role": platform_role,
        "organizations": organizations,
        "branches": branches,
        "permissions_by_branch": permissions_by_branch,
        "is_super_admin": False,
    }


def _obtener_gemini_settings():
    """Read provider credentials and model routing only from Streamlit Secrets."""
    try:
        api_key = st.secrets.get("GEMINI_API_KEY", "")
        model = st.secrets.get("GEMINI_MODEL", "gemini-3.8-flash")
        fallback_model = st.secrets.get(
            "GEMINI_FALLBACK_MODEL",
            "gemini-3.5-flash-lite",
        )
    except Exception:
        api_key = ""
        model = "gemini-3.8-flash"
        fallback_model = "gemini-3.5-flash-lite"
    return (
        str(api_key or "").strip(),
        str(model or "gemini-3.8-flash").strip(),
        str(fallback_model or "").strip(),
    )


def _render_chat(context, supabase):
    """Premium chat workspace shared by every PRI role."""
    user_id = str(context.get("user_id") or "")
    owner_key = "pri_ai_chat_user_id"
    history_key = "pri_ai_chat_history"

    if st.session_state.get(owner_key) != user_id:
        st.session_state[owner_key] = user_id
        st.session_state[history_key] = []

    history = st.session_state.setdefault(history_key, [])
    api_key, model, fallback_model = _obtener_gemini_settings()

    st.markdown(
        """
        <style>
        .pri-chat-shell {
            border: 1px solid rgba(83, 190, 202, .22);
            border-radius: 22px;
            overflow: hidden;
            background: linear-gradient(145deg, rgba(12, 29, 48, .96), rgba(9, 20, 36, .96));
            box-shadow: 0 18px 48px rgba(0, 0, 0, .18);
            margin: 8px 0 18px 0;
        }
        .pri-chat-top {
            display:flex; align-items:center; justify-content:space-between;
            gap:14px; padding:18px 22px;
            border-bottom:1px solid rgba(130, 170, 190, .14);
            background:linear-gradient(100deg, rgba(25, 66, 83, .45), rgba(17, 37, 61, .18));
        }
        .pri-chat-brand {display:flex;align-items:center;gap:12px;min-width:0;}
        .pri-chat-orb {
            width:42px;height:42px;border-radius:14px;display:flex;
            align-items:center;justify-content:center;flex-shrink:0;
            color:#06252b;font-size:19px;font-weight:900;
            background:linear-gradient(135deg,#66e0cf,#36a9d5);
            box-shadow:0 0 24px rgba(69,205,187,.22);
        }
        .pri-chat-title {color:#f0f7fb;font-size:15px;font-weight:800;letter-spacing:.1px;}
        .pri-chat-subtitle {color:#91aabd;font-size:11px;margin-top:3px;}
        .pri-chat-status {
            display:flex;align-items:center;gap:7px;color:#8fdcc9;
            border:1px solid rgba(86,207,177,.22);background:rgba(48,145,124,.10);
            border-radius:999px;padding:6px 10px;font-size:10px;font-weight:800;
            letter-spacing:.7px;white-space:nowrap;
        }
        .pri-chat-dot {width:7px;height:7px;border-radius:50%;background:#55d6ad;
            box-shadow:0 0 10px rgba(85,214,173,.7);}
        .pri-chat-intro {padding:15px 22px 2px;color:#a8bdcb;font-size:12px;line-height:1.6;}
        .pri-chat-empty {
            margin:12px 0 18px;padding:25px 20px;text-align:center;
            border:1px dashed rgba(115,174,191,.25);border-radius:18px;
            background:radial-gradient(ellipse at 50% 0%,rgba(48,126,144,.13),transparent 68%);
        }
        .pri-chat-empty-icon {font-size:27px;margin-bottom:8px;}
        .pri-chat-empty-title {color:#edf6fa;font-size:18px;font-weight:800;margin-bottom:6px;}
        .pri-chat-empty-copy {color:#91aabd;font-size:12px;max-width:490px;margin:0 auto;line-height:1.6;}
        div[data-testid="stChatMessage"] {
            background:rgba(14, 31, 49, .54);
            border:1px solid rgba(125, 165, 185, .11);
            border-radius:16px;padding:13px 15px;margin:10px 0;
        }
        div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {
            background:rgba(24, 66, 83, .36);
            border-color:rgba(69,205,187,.18);
        }
        div[data-testid="stChatInput"] {
            border:1px solid rgba(78,190,190,.34)!important;
            border-radius:17px!important;
            background:rgba(8,22,38,.96)!important;
            box-shadow:0 0 0 3px rgba(69,205,187,.045),0 12px 30px rgba(0,0,0,.15);
            padding:5px!important;
        }
        div[data-testid="stChatInput"]:focus-within {
            border-color:rgba(69,205,187,.75)!important;
            box-shadow:0 0 0 3px rgba(69,205,187,.12),0 12px 30px rgba(0,0,0,.18);
        }
        div[data-testid="stChatInput"] textarea {
            color:#edf6fa!important;font-size:14px!important;
        }
        div[data-testid="stChatInput"] textarea::placeholder {color:#7893a7!important;}
        div[data-testid="stChatInput"] button {
            border-radius:12px!important;background:linear-gradient(135deg,#55d7c3,#369fc7)!important;
            color:#06252b!important;border:0!important;
        }
        .pri-chat-footnote {color:#718da1;font-size:10px;text-align:center;margin:8px 0 0;}
        </style>
        """,
        unsafe_allow_html=True,
    )

    quota_wait = _gemini_quota_wait_seconds()
    status_label = (
        "CUOTA EN ESPERA" if api_key and quota_wait > 0
        else "GEMINI CONECTADO" if api_key
        else "CONFIGURACIÓN PENDIENTE"
    )
    status_class = "pri-chat-status"
    st.markdown(
        f"""
        <div class="pri-chat-shell">
          <div class="pri-chat-top">
            <div class="pri-chat-brand">
              <div class="pri-chat-orb">✦</div>
              <div>
                <div class="pri-chat-title">PRI AI · Asistente inteligente</div>
                <div class="pri-chat-subtitle">Panama Retail Intelligence</div>
              </div>
            </div>
            <div class="{status_class}"><span class="pri-chat-dot"></span>{status_label}</div>
          </div>
          <div class="pri-chat-intro">
            Conversa con tu asistente. Las respuestas y consultas de datos respetan
            tu organización, tus sucursales y los permisos de tu cuenta.
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not api_key:
        st.warning(
            "Gemini todavía no está disponible. Configura GEMINI_API_KEY "
            "en los Secrets de Streamlit para activar el asistente."
        )
        return

    fallback_label = (
        f" · Alternativo: {fallback_model}"
        if fallback_model and fallback_model.lower() != model.lower()
        else " · Sin modelo alternativo configurado"
    )
    st.caption(
        f"Modelo principal: {model}{fallback_label} · "
        "Consultas autorizadas de solo lectura"
    )

    if not history:
        st.markdown(
            """
            <div class="pri-chat-empty">
              <div class="pri-chat-empty-icon">✧</div>
              <div class="pri-chat-empty-title">¿En qué puedo ayudarte?</div>
              <div class="pri-chat-empty-copy">
                Pregunta sobre PRI, solicita orientación o analiza la información
                de las sucursales a las que tienes acceso.
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        suggestion_cols = st.columns(3)
        suggestions = [
            ("▦  Mis accesos", "¿A qué organizaciones y sucursales tengo acceso?"),
            ("↗  Ventas", "¿Qué información de ventas puedes consultar?"),
            ("✦  Ayuda", "¿Cómo puedes ayudarme dentro de PRI?"),
        ]
        for col, (label, value) in zip(suggestion_cols, suggestions):
            with col:
                if st.button(label, key=f"pri_ai_suggestion_{len(history)}_{label}", use_container_width=True):
                    st.session_state["pri_ai_pending_prompt"] = value
                    st.rerun()

    for message in history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message.get("diagnostics"):
                st.caption(message["diagnostics"])

    prompt = st.session_state.pop("pri_ai_pending_prompt", None)
    typed_prompt = st.chat_input(
        "Escribe tu pregunta aquí…",
        key="pri_ai_chat_input",
    )
    prompt = typed_prompt or prompt
    if quota_wait > 0:
        minutes = max(1, (quota_wait + 59) // 60)
        if prompt:
            # Preserve a submitted prompt while the shared quota circuit is open.
            # It will be processed automatically on the next rerun after cooldown.
            st.session_state["pri_ai_pending_prompt"] = prompt
        st.warning(
            f"PRI AI pausó temporalmente las solicitudes a Gemini por un límite "
            f"de cuota (429). Reintenta en aproximadamente {minutes} minuto(s). "
            "La pausa se comparte entre las sesiones de esta instancia de PRI."
        )
        if prompt:
            st.info(
                "Tu mensaje quedó guardado en esta sesión. Cuando termine la pausa, "
                "actualiza PRI AI para procesarlo."
            )
        return
    if not prompt:
        st.markdown(
            '<div class="pri-chat-footnote">PRI AI puede equivocarse. Verifica los datos importantes antes de tomar decisiones.</div>',
            unsafe_allow_html=True,
        )
        return

    history_for_turn = history[-12:]
    history.append({"role": "user", "content": prompt})

    with st.chat_message("user"):
        st.markdown(prompt)

    diagnostics = None
    with st.chat_message("assistant"):
        with st.spinner("PRI AI está preparando tu respuesta…"):
            try:
                result = orchestrate_turn(
                    supabase=supabase,
                    user_message=prompt,
                    history=history_for_turn,
                    api_key=api_key,
                    model=model,
                    fallback_model=fallback_model,
                )
                _clear_gemini_quota_guard()
                reply = result.get("reply") or "No se recibió una respuesta."
                used_model = result.get("model_used")
                timings = result.get("timings_ms") or {}
                total_seconds = timings.get("total")
                if used_model:
                    model_note = (
                        "modelo alternativo" if used_model.lower() != model.lower()
                        else "modelo principal"
                    )
                    diagnostics = (
                        f"Generada con {model_note} · {total_seconds / 1000:.1f} s"
                        if isinstance(total_seconds, (int, float))
                        else f"Generada con {model_note}"
                    )
            except (AuthorizationError, PermissionError):
                reply = (
                    "Tu sesión o tus permisos cambiaron. Actualiza la página "
                    "e inicia sesión nuevamente si el problema continúa."
                )
            except OrchestrationError as error:
                status_code = str(getattr(error, "status_code", "") or "").upper()
                if status_code in {"429", "RESOURCE_EXHAUSTED"}:
                    delay = _register_gemini_quota_error()
                    minutes = max(1, (delay + 59) // 60)
                    reply = (
                        "Gemini alcanzó un límite de cuota (429). Para evitar "
                        "seguir consumiendo solicitudes, PRI AI activó una pausa "
                        f"compartida de {minutes} minutos. Revisa RPM, TPM y RPD "
                        "en Google AI Studio antes de volver a probar."
                    )
                else:
                    reply = str(error)
            except Exception:
                reply = (
                    "Ocurrió un error inesperado al procesar tu solicitud. "
                    "No se confirmó ninguna operación de escritura."
                )
        st.markdown(reply)
        if diagnostics:
            st.caption(diagnostics)

    history.append({
        "role": "assistant",
        "content": reply,
        **({"diagnostics": diagnostics} if diagnostics else {}),
    })
    st.session_state[history_key] = history[-24:]
    st.rerun()


def mostrar_pri_ai(supabase=None):
    """Interfaz compartida de PRI AI para los cinco roles de la plataforma."""
    if supabase is None:
        from src.supabase_client import get_supabase_client
        supabase = get_supabase_client()

    st.markdown(
        """
        <div style="color:#45CDBB;font-size:11px;font-weight:800;
        letter-spacing:2px;text-transform:uppercase;margin-bottom:8px;">
            PRI AI / INTELIGENCIA ASISTIDA
        </div>
        <div style="font-size:31px;font-weight:800;letter-spacing:-.7px;
        color:inherit;line-height:1.2;">Tu asistente PRI</div>
        <div style="color:#91A5B9;font-size:14px;line-height:1.65;
        margin-top:8px;margin-bottom:22px;">
            Un asistente central que respeta tu identidad, organización,
            sucursales y permisos dentro de Panama Retail Intelligence.
        </div>
        """,
        unsafe_allow_html=True,
    )

    try:
        context = _obtener_contexto_autorizado(supabase)
    except PermissionError as error:
        st.error(str(error))
        return
    except Exception:
        st.error(
            "No fue posible construir tu contexto de acceso. "
            "PRI AI no mostrará datos hasta verificar tu autorización."
        )
        return

    role_labels = {
        "super_admin": "SUPER ADMIN",
        "owner": "OWNER",
        "manager": "MANAGER",
        "analyst": "ANALYST",
        "employee": "EMPLOYEE",
    }
    role_label = role_labels.get(
        context["platform_role"],
        context["platform_role"].upper() or "USUARIO",
    )

    left, right = st.columns([3, 1])
    with left:
        st.markdown(f"**Hola, {context['name']}**")
        st.caption(f"Sesión verificada · {role_label}")
    with right:
        if st.button("↻ Actualizar permisos", key="pri_ai_refresh_context"):
            st.rerun()

    st.divider()

    if context["is_super_admin"]:
        st.success(
            "Acceso global de Super Admin verificado. "
            "El alcance incluye la administración de la plataforma."
        )
    else:
        st.info(
            "Tu contexto se obtuvo mediante tu sesión autenticada y las "
            "políticas RLS de Supabase. Solo se muestran organizaciones, "
            "sucursales y permisos visibles para tu cuenta."
        )

    metric1, metric2, metric3 = st.columns(3)
    metric1.metric("Organizaciones", len(context["organizations"]))
    metric2.metric("Sucursales accesibles", len(context["branches"]))
    if context["is_super_admin"]:
        metric3.metric("Alcance", "Global")
    else:
        permission_count = len({
            permission
            for values in context["permissions_by_branch"].values()
            for permission in values
        })
        metric3.metric("Permisos disponibles", permission_count)

    with st.expander("Ver mi alcance y permisos", expanded=False):
        for organization in context["organizations"]:
            org_id = str(organization["id"])
            st.markdown(f"**{organization.get('name') or 'Organización'}**")
            org_branches = [
                branch for branch in context["branches"]
                if str(branch.get("organization_id")) == org_id
            ]
            if not org_branches:
                st.caption("No hay sucursales accesibles en esta organización.")
            for branch in org_branches:
                st.markdown(
                    f"- **{branch.get('name') or 'Sucursal'}** "
                    f"(ID {branch.get('id')})"
                )
                if not context["is_super_admin"]:
                    keys = context["permissions_by_branch"].get(
                        str(branch.get("id")), []
                    )
                    st.caption(
                        "Permisos: " + (
                            ", ".join(keys) if keys else "Sin permisos asignados"
                        )
                    )

    st.divider()
    _render_chat(context, supabase)
