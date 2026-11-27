"""Shared PRI AI workspace for all platform roles."""
import streamlit as st

from src.pri_ai_core.orchestrator import OrchestrationError, orchestrate_turn
from src.pri_ai_core.security import AuthorizationError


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
    """Read provider credentials only from Streamlit Secrets."""
    try:
        api_key = st.secrets.get("GEMINI_API_KEY", "")
        model = st.secrets.get("GEMINI_MODEL", "gemini-3.8-flash")
    except Exception:
        api_key = ""
        model = "gemini-3.8-flash"
    return str(api_key or "").strip(), str(model or "gemini-3.8-flash").strip()


def _render_chat(context):
    user_id = str(context.get("user_id") or "")
    owner_key = "pri_ai_chat_user_id"
    history_key = "pri_ai_chat_history"

    if st.session_state.get(owner_key) != user_id:
        st.session_state[owner_key] = user_id
        st.session_state[history_key] = []

    history = st.session_state.setdefault(history_key, [])
    st.subheader("Conversación con PRI AI")

    api_key, model = _obtener_gemini_settings()
    if not api_key:
        st.warning(
            "Gemini todavía no está disponible. Configura GEMINI_API_KEY "
            "en los Secrets de Streamlit para activar el asistente."
        )
        return

    st.caption(
        f"Motor: Google Gemini · {model} · Herramientas autorizadas de solo lectura"
    )

    for message in history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    prompt = st.chat_input(
        "Pregúntale a PRI AI sobre tu plataforma o tus datos autorizados...",
        key="pri_ai_chat_input",
    )
    if not prompt:
        return

    history_for_turn = history[-12:]
    history.append({"role": "user", "content": prompt})

    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("PRI AI está analizando tu solicitud..."):
            try:
                result = orchestrate_turn(
                    supabase=st.session_state.get("_pri_ai_supabase") or None,
                    user_message=prompt,
                    history=history_for_turn,
                    api_key=api_key,
                    model=model,
                )
                reply = result.get("reply") or "No se recibió una respuesta."
            except (AuthorizationError, PermissionError):
                reply = (
                    "Tu sesión o tus permisos cambiaron. Actualiza la página "
                    "e inicia sesión nuevamente si el problema continúa."
                )
            except OrchestrationError as error:
                reply = str(error)
            except Exception:
                reply = (
                    "Ocurrió un error inesperado al procesar tu solicitud. "
                    "No se confirmó ninguna operación de escritura."
                )
            st.markdown(reply)

    history.append({"role": "assistant", "content": reply})
    st.session_state[history_key] = history[-24:]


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
    _render_chat(context)
