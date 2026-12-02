
import streamlit as st
from supabase import create_client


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
