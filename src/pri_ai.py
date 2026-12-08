"""Shared PRI AI workspace, powered by the PRI AI Core cognitive coordinator."""
import streamlit as st

from src.pri_ai_core.orchestrator import OrchestrationError, run_cognitive_turn
from src.pri_ai_core.security import AuthorizationError, get_current_principal
from src.pri_ai_core.consent import (
    CONSENT_NOTICE_VERSION,
    PriAIConsentError,
    get_organization_processing_consents,
    set_organization_processing_consent,
)
from src.pri_ai_core.settings import (
    AVAILABLE_QWEN_MODELS,
    QWEN_MODEL_LABELS,
    PriAISettingsError,
    get_global_model_settings,
    set_global_model,
)


def _obtener_contexto_autorizado(supabase):
    """
    Obtiene el contexto visual desde el mismo Security Engine que protege
    las herramientas de PRI AI. La sesión autenticada y RLS determinan
    identidad, organizaciones, sucursales y permisos; session_state no concede
    acceso ni se usa como fuente de identidad.
    """
    principal = get_current_principal(supabase)
    return {
        "user_id": principal["user_id"],
        "name": principal.get("full_name") or "Usuario PRI",
        "platform_role": principal["platform_role"],
        "organization_roles": principal.get("organization_roles", []),
        "organizations": principal["organizations"],
        "branches": principal["branches"],
        "permissions_by_branch": principal["permissions_by_branch"],
        "permissions_by_organization": principal.get(
            "permissions_by_organization", {}
        ),
        "is_super_admin": principal["is_super_admin"],
    }


def _obtener_qwen_settings():
    """Read Qwen credentials, model and Cloudflare account endpoint from Streamlit Secrets."""
    try:
        api_key = st.secrets.get("QWEN_API_KEY", "")
        base_url = st.secrets.get("QWEN_BASE_URL", "")
    except Exception:
        api_key, base_url = "", ""
    return str(api_key or "").strip(), str(base_url or "").strip()


def _obtener_allowed_organization_ids() -> set[int]:
    """Pilot allowlist: only Grupo David (organization 11) unless explicitly changed."""
    try:
        raw = st.secrets.get("PRI_AI_ORGANIZATION_ALLOWLIST", "11")
    except Exception:
        raw = "11"
    values = raw if isinstance(raw, (list, tuple, set)) else str(raw).split(",")
    allowed = set()
    for value in values:
        try:
            parsed = int(str(value).strip())
        except (TypeError, ValueError):
            continue
        if parsed > 0:
            allowed.add(parsed)
    return allowed



def _obtener_cloudflare_dpa_reviewed() -> bool:
    """Fail closed until the applicable Cloudflare data-processing terms are reviewed."""
    try:
        value = st.secrets.get("PRI_AI_CLOUDFLARE_DPA_REVIEWED", False)
    except Exception:
        return False
    return value is True or (
        isinstance(value, str) and value.strip().lower() == "true"
    )


def _obtener_pri_ai_provider():
    """PRI AI is intentionally locked to the Qwen provider."""
    return "qwen"


def _render_chat(context, supabase):
    """Premium chat workspace shared by every PRI role."""
    user_id = str(context.get("user_id") or "")
    owner_key = "pri_ai_chat_user_id"
    history_key = "pri_ai_chat_history"

    if st.session_state.get(owner_key) != user_id:
        st.session_state[owner_key] = user_id
        st.session_state[history_key] = []

    history = st.session_state.setdefault(history_key, [])
    api_key, base_url = _obtener_qwen_settings()
    provider_name = _obtener_pri_ai_provider()

    try:
        global_settings = get_global_model_settings(supabase)
    except PriAISettingsError as error:
        st.error(str(error))
        st.info(
            "PRI AI está pausado hasta que se verifique su configuración global. "
            "Contacta al Super Admin."
        )
        return

    model = global_settings["model"]

    # Tenant consent is read through the authenticated client and RLS.
    allowed_organization_ids = _obtener_allowed_organization_ids()
    try:
        principal = get_current_principal(supabase)
        consents = get_organization_processing_consents(supabase, principal)
    except (AuthorizationError, PriAIConsentError) as error:
        st.warning(
            "PRI AI permanece pausado: no se pudo verificar el consentimiento "
            "por organización. Aplica la migración de consentimiento y vuelve a cargar."
        )
        st.caption(str(error))
        return

    owner_org_ids = {
        int(item["organization_id"])
        for item in principal.get("organization_roles", [])
        if isinstance(item, dict) and item.get("role_slug") == "owner"
        and str(item.get("organization_id", "")).isdigit()
    }
    eligible_orgs = [
        item for item in principal.get("organizations", [])
        if isinstance(item, dict) and item.get("is_active") is True
        and str(item.get("id", "")).isdigit()
        and int(item["id"]) in allowed_organization_ids
    ]
    if eligible_orgs:
        with st.expander("Autorización de datos para PRI AI", expanded=not any(
            int(item["id"]) in consents for item in eligible_orgs
        )):
            dpa_reviewed = _obtener_cloudflare_dpa_reviewed()
            if not dpa_reviewed:
                st.warning(
                    "La revisión de los términos de tratamiento de datos de Cloudflare "
                    "sigue pendiente. PRI AI no enviará datos comerciales hasta completar "
                    "esa revisión y habilitar la aprobación administrativa."
                )
            st.caption(
                "PRI AI enviará a Cloudflare Workers AI (Qwen) el mensaje y los "
                "resultados de las consultas autorizadas que sean necesarios para "
                "responder. El consentimiento se aplica únicamente a esta organización. "
                "No habilita otras organizaciones ni modifica permisos de sucursal."
            )
            st.caption(f"Aviso de consentimiento: {CONSENT_NOTICE_VERSION}")
            for organization in eligible_orgs:
                organization_id = int(organization["id"])
                approved = organization_id in consents
                role_is_owner = organization_id in owner_org_ids
                st.markdown(f"**{organization.get('name', 'Organización')}**")
                if approved:
                    st.success("Procesamiento externo autorizado para esta organización.")
                    if role_is_owner and st.button(
                        "Revocar autorización",
                        key=f"pri_ai_revoke_org_{organization_id}",
                    ):
                        try:
                            set_organization_processing_consent(
                                supabase, principal, organization_id, approved=False
                            )
                        except PriAIConsentError as error:
                            st.error(str(error))
                        else:
                            st.success("Autorización revocada. Las próximas consultas quedarán bloqueadas.")
                            st.rerun()
                elif role_is_owner:
                    acknowledged = st.checkbox(
                        "Confirmo que autorizo el envío de mis preguntas y de los resultados comerciales necesarios a Cloudflare Workers AI para procesarlos con Qwen.",
                        key=f"pri_ai_consent_ack_{organization_id}",
                    )
                    if st.button(
                        "Autorizar PRI AI para esta organización",
                        key=f"pri_ai_approve_org_{organization_id}",
                        disabled=(not acknowledged or not dpa_reviewed),
                    ):
                        try:
                            set_organization_processing_consent(
                                supabase, principal, organization_id, approved=True
                            )
                        except PriAIConsentError as error:
                            st.error(str(error))
                        else:
                            st.success("Consentimiento guardado para esta organización.")
                            st.rerun()
                else:
                    st.info("El Owner de esta organización debe autorizar PRI AI.")
    approved_organization_ids = sorted(
        organization_id for organization_id in consents
        if organization_id in allowed_organization_ids
    ) if _obtener_cloudflare_dpa_reviewed() else []
    if context.get("is_super_admin"):
        st.markdown("**Configuración global de PRI AI**")
        selected_model = st.selectbox(
            "Modelo activo para toda la plataforma",
            options=list(AVAILABLE_QWEN_MODELS),
            index=AVAILABLE_QWEN_MODELS.index(model),
            format_func=lambda value: QWEN_MODEL_LABELS[value],
            key=f"pri_ai_global_model_selector_{user_id}_{model}",
            help=(
                "Este cambio se aplica a todos los usuarios de PRI. "
                "Solo el Super Admin puede modificarlo."
            ),
        )
        if st.button(
            "Guardar modelo global",
            key="pri_ai_save_global_model",
            disabled=selected_model == model,
        ):
            try:
                set_global_model(supabase, context, selected_model)
            except PriAISettingsError as error:
                st.error(str(error))
            else:
                st.success("Modelo global actualizado para todos los usuarios.")
                st.rerun()
    else:
        st.caption(
            "Modelo activo de PRI AI: "
            f"{QWEN_MODEL_LABELS[model]} · Configurado por el Super Admin"
        )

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

    status_label = (
        "CONFIGURACIÓN PENDIENTE" if not api_key or not base_url
        else "CREDENCIALES PRESENTES"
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

    if not api_key or not base_url:
        st.warning(
            "PRI Intelligence está pausado. Configura QWEN_API_KEY (token Cloudflare) y QWEN_BASE_URL (endpoint Cloudflare) "
            "en los Secrets de Streamlit. No se enviarán datos comerciales hasta "
            "que el proveedor esté correctamente configurado."
        )
        return

    st.caption(
        f"Modelo activo: {QWEN_MODEL_LABELS[model]} · Consultas autorizadas de solo lectura"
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
                result = run_cognitive_turn(
                    supabase=supabase,
                    user_message=prompt,
                    history=history_for_turn,
                    api_key=api_key,
                    model=model,
                    provider_name=provider_name,
                    base_url=base_url,
                    approved_organization_ids=approved_organization_ids,
                )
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
            except (OrchestrationError, PriAIConsentError) as error:
                status_code = str(getattr(error, "status_code", "") or "").upper()
                if status_code in {"429", "RESOURCE_EXHAUSTED"}:
                    reply = (
                        "Qwen alcanzó un límite de uso o cuota (429). "
                        "Espera antes de volver a intentarlo y revisa tu cuota en Cloudflare Workers AI."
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

    if context["is_super_admin"]:
        role_label = "SUPER ADMIN"
    else:
        organization_roles = context.get("organization_roles", [])
        role_names = sorted({
            str(item.get("role_name") or item.get("role_slug") or "ROL").upper()
            for item in organization_roles
            if isinstance(item, dict)
        })
        if len(role_names) == 1:
            role_label = role_names[0]
        elif role_names:
            role_label = "ROLES POR ORGANIZACIÓN"
        else:
            role_label = "SIN ROL ORGANIZACIONAL"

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
        roles_by_org = {
            str(item.get("organization_id")): item
            for item in context.get("organization_roles", [])
            if isinstance(item, dict)
        }
        for organization in context["organizations"]:
            org_id = str(organization["id"])
            st.markdown(f"**{organization.get('name') or 'Organización'}**")
            if not context["is_super_admin"]:
                assigned_role = roles_by_org.get(org_id)
                if assigned_role:
                    st.caption(
                        "Rol organizacional: "
                        f"{assigned_role.get('role_name') or assigned_role.get('role_slug')}"
                    )
                org_permissions = context.get(
                    "permissions_by_organization", {}
                ).get(org_id, [])
                if org_permissions:
                    st.caption(
                        "Permisos de organización: "
                        + ", ".join(org_permissions)
                    )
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
