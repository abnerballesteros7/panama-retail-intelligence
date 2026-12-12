
import streamlit as st
from supabase import AuthClientOptions, create_client


def get_supabase_client():

    if "supabase_client" not in st.session_state:

        supabase_url = st.secrets["SUPABASE_URL"]
        supabase_key = st.secrets["SUPABASE_KEY"]

        st.session_state["supabase_client"] = create_client(
            supabase_url,
            supabase_key
        )

    return st.session_state["supabase_client"]


def get_supabase_admin_client():
    """Return the server-side service-role client only to a verified active Super Admin."""
    # Enforce authorization at the credential boundary, not only at UI call sites.
    from src.auth import validate_session

    supabase = get_supabase_client()
    session_valid = validate_session(supabase)
    # validate_session refreshes the cached profile from Supabase; read it only after.
    profile = st.session_state.get("profile") or {}
    if (
        not session_valid
        or str(profile.get("role") or "").strip().lower() != "super_admin"
        or profile.get("is_active") is not True
    ):
        st.session_state.pop("supabase_admin_client", None)
        raise PermissionError(
            "El cliente service_role está reservado al Super Admin activo y verificado."
        )

    if "supabase_admin_client" not in st.session_state:
        supabase_url = st.secrets["SUPABASE_URL"]
        service_role_key = st.secrets["SUPABASE_SERVICE_ROLE_KEY"]
        st.session_state["supabase_admin_client"] = create_client(
            supabase_url,
            service_role_key,
        )

    return st.session_state["supabase_admin_client"]


def get_supabase_admin_client_for_org_owner(organization_id: int):
    """Return the server-side provisioning client only to an active Owner of this organization."""
    from src.auth import validate_session
    from src.pri_ai_core.security import get_current_principal, has_permission

    supabase = get_supabase_client()
    if not validate_session(supabase):
        st.session_state.pop("supabase_admin_client", None)
        raise PermissionError("La sesión no está activa o verificada.")
    principal = get_current_principal(supabase)
    owner_membership = any(
        item.get("organization_id") == organization_id and item.get("role_slug") == "owner"
        for item in principal.get("organization_roles", [])
        if isinstance(item, dict)
    )
    if not owner_membership or not has_permission(principal, "organization.manage", organization_id=organization_id):
        st.session_state.pop("supabase_admin_client", None)
        raise PermissionError("Solo el Owner activo puede administrar usuarios de su organización.")
    if "supabase_admin_client" not in st.session_state:
        st.session_state["supabase_admin_client"] = create_client(
            st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_SERVICE_ROLE_KEY"]
        )
    return st.session_state["supabase_admin_client"]



def get_supabase_recovery_client():
    """Return a session-scoped implicit-flow client dedicated to password recovery.

    Supabase PKCE callbacks require the original code verifier to survive
    across the email round trip. Streamlit may create a new browser/server
    session when the user opens the email link, so recovery uses implicit
    callbacks instead. The normal sign-in client remains PKCE.
    """
    if "supabase_recovery_client" not in st.session_state:
        st.session_state["supabase_recovery_client"] = create_client(
            st.secrets["SUPABASE_URL"],
            st.secrets["SUPABASE_KEY"],
            auth=AuthClientOptions(flow_type="implicit"),
        )
    return st.session_state["supabase_recovery_client"]
