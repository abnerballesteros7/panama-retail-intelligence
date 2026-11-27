import streamlit as st

from src.supabase_client import get_supabase_client


def login(email, password, captcha_token):
    if not captcha_token:
        raise Exception("Debes completar la verificación de seguridad.")

    supabase = get_supabase_client()
    response = supabase.auth.sign_in_with_password({
        "email": email,
        "password": password,
        "options": {"captcha_token": captcha_token}
    })

    user = response.user
    if not user:
        raise Exception("No se pudo autenticar al usuario.")

    profile_response = (
        supabase.table("profiles")
        .select("id, full_name, role, is_active, supermarket_id")
        .eq("id", str(user.id))
        .single()
        .execute()
    )
    profile = profile_response.data

    if not profile or not profile["is_active"]:
        supabase.auth.sign_out()
        raise Exception("Tu cuenta está inactiva o no tiene perfil autorizado.")

    # El Super Admin es una cuenta global y no necesita membresía de organización.
    # Todos los demás usuarios deben tener al menos una membresía activa en PRI.
    if str(profile.get("role", "")).strip().lower() != "super_admin":
        membership_response = (
            supabase.table("organization_members")
            .select("organization_id")
            .eq("user_id", str(user.id))
            .eq("is_active", True)
            .limit(1)
            .execute()
        )

        if not membership_response.data:
            supabase.auth.sign_out()
            raise Exception(
                "Tu cuenta no tiene una membresía activa en ninguna organización. "
                "Contacta al Super Admin de PRI."
            )

    st.session_state["user"] = {"id": str(user.id), "email": user.email}
    st.session_state["profile"] = profile


def logout():
    supabase = get_supabase_client()
    supabase.auth.sign_out()
    st.session_state.pop("user", None)
    st.session_state.pop("profile", None)
    st.session_state.pop("pri_invite_verified", None)
    st.session_state.pop("pri_invite_user_id", None)
