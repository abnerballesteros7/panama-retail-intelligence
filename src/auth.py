import streamlit as st

from src.supabase_client import get_supabase_client
from src.db_pagination import fetch_all_pages


VALID_PLATFORM_ROLES = {
    "super_admin",
    "owner",
    "manager",
    "analyst",
    "employee",
}


def _clear_auth_state():
    """Remove all authentication-related values from the Streamlit session."""
    for key in (
        "user",
        "profile",
        "pri_auth_verified",
        "pri_auth_user_id",
        "pri_auth_email",
        "pri_auth_type",
        "pri_invite_verified",
        "pri_invite_user_id",
        "pri_invite_email",
        "pri_recovery_email",
        "pri_recovery_code_requested",
        "pri_commercial_demo_open",
        # Never retain a privileged client across logout or session invalidation.
        "supabase_admin_client",
    ):
        st.session_state.pop(key, None)


def _invalidate_session(supabase):
    """Fail closed when the current identity or authorization is invalid."""
    try:
        supabase.auth.sign_out()
    except Exception as error:
        # Local state must still be cleared if the remote sign-out fails.
        print(f"PRI: no se pudo cerrar la sesión remota: {error}")
    finally:
        _clear_auth_state()



def _get_verified_auth_user(supabase, expected_user_id):
    """Return the server-verified Supabase identity bound to an expected user ID."""
    expected_user_id = str(expected_user_id or "").strip()
    if not expected_user_id:
        raise PermissionError("El enlace de autenticación no tiene un usuario válido.")

    auth_response = supabase.auth.get_user()
    auth_user = getattr(auth_response, "user", None)
    authenticated_user_id = str(
        getattr(auth_user, "id", "") or ""
    ).strip()

    if not authenticated_user_id or authenticated_user_id != expected_user_id:
        raise PermissionError(
            "La sesión autenticada no coincide con el usuario del enlace."
        )

    return auth_user


def _load_authorized_profile(supabase, user_id):
    """Load fresh profile and verify current organization membership."""
    profile_response = (
        supabase.table("profiles")
        .select("id, full_name, role, is_active, supermarket_id")
        .eq("id", user_id)
        .single()
        .execute()
    )
    profile = profile_response.data

    if not profile or str(profile.get("id")) != str(user_id):
        raise PermissionError("La cuenta no tiene un perfil válido en PRI.")

    if profile.get("is_active") is not True:
        raise PermissionError("La cuenta de PRI está inactiva.")

    role = str(profile.get("role") or "").strip().lower()
    if role not in VALID_PLATFORM_ROLES:
        raise PermissionError("La cuenta tiene un rol de plataforma no válido.")

    if role != "super_admin":
        memberships = fetch_all_pages(
            supabase.table("organization_members")
            .select("organization_id, role")
            .eq("user_id", str(user_id))
            .eq("is_active", True)
            .order("organization_id"),
            page_size=1000,
        )
        organization_ids = sorted({
            row.get("organization_id")
            for row in memberships
            if row.get("organization_id") is not None
        })

        if not organization_ids:
            raise PermissionError(
                "La cuenta no tiene una membresía activa en PRI."
            )

        # profiles.role is the platform-level identity used by legacy
        # navigation. organization_members.role is tenant-scoped and may
        # legitimately differ between organizations for the same user.
        # Never require a global role to equal every tenant membership role.
        membership_roles_by_org = {
            row.get("organization_id"): str(row.get("role") or "").strip().lower()
            for row in memberships
            if row.get("organization_id") is not None
        }
        if any(member_role not in VALID_PLATFORM_ROLES - {"super_admin"}
               for member_role in membership_roles_by_org.values()):
            raise PermissionError("La cuenta tiene una membresía con rol no válido.")

        organizations = fetch_all_pages(
            supabase.table("organizations")
            .select("id, is_active")
            .in_("id", organization_ids)
            .order("id"),
            page_size=1000,
        )
        active_organization_ids = {
            row.get("id") for row in organizations
            if row.get("is_active") is True
        }

        if not any(
            row.get("organization_id") in active_organization_ids
            for row in memberships
        ):
            raise PermissionError(
                "La cuenta no pertenece a una organización activa en PRI."
            )

        # Branch requirements are evaluated per tenant membership, not
        # against the global profile role. An Owner membership does not need
        # individual branch grants; operational memberships do.
        operational_org_ids = {
            org_id
            for org_id, member_role in membership_roles_by_org.items()
            if member_role != "owner" and org_id in active_organization_ids
        }
        if operational_org_ids:
            access_rows = fetch_all_pages(
                supabase.table("user_supermarket_access")
                .select("supermarket_id")
                .eq("user_id", str(user_id))
                .eq("is_active", True)
                .order("supermarket_id"),
                page_size=1000,
            )
            supermarket_ids = sorted({
                row.get("supermarket_id")
                for row in access_rows
                if row.get("supermarket_id") is not None
            })
            valid_branch_ids = set()
            if supermarket_ids:
                branches = fetch_all_pages(
                    supabase.table("Supermarkets")
                    .select("id, organization_id, is_active")
                    .in_("id", supermarket_ids)
                    .order("id"),
                    page_size=1000,
                )
                valid_branch_ids = {
                    row.get("id")
                    for row in branches
                    if row.get("is_active") is True
                    and row.get("organization_id") in operational_org_ids
                }
            # A user may belong to an organization with no internal branches
            # (e.g. a distributor). In that case login remains organization-
            # scoped; branch-level data stays unavailable until assigned.
            if supermarket_ids and not valid_branch_ids:
                raise PermissionError(
                    "La cuenta no tiene acceso a una sucursal activa de su organización."
                )

    return profile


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

    try:
        profile = _load_authorized_profile(supabase, str(user.id))
    except Exception:
        # Do not leave a valid Supabase session behind when PRI authorization
        # fails after the credentials were accepted.
        _invalidate_session(supabase)
        raise

    st.session_state["user"] = {
        "id": str(user.id),
        "email": user.email or email
    }
    st.session_state["profile"] = profile


def validate_session(supabase=None):
    """
    Revalidate identity and authorization against Supabase on every app rerun.

    Streamlit session-state values are only a cache; they are never treated as
    the source of truth for the authenticated user or current account status.
    """
    cached_user = st.session_state.get("user") or {}
    cached_profile = st.session_state.get("profile") or {}

    if not cached_user.get("id") or not cached_profile.get("id"):
        return False

    supabase = supabase or get_supabase_client()

    try:
        auth_response = supabase.auth.get_user()
        auth_user = getattr(auth_response, "user", None)
        authenticated_user_id = str(getattr(auth_user, "id", "") or "")

        if (
            not authenticated_user_id
            or authenticated_user_id != str(cached_user.get("id"))
            or authenticated_user_id != str(cached_profile.get("id"))
        ):
            raise PermissionError("La sesión autenticada no coincide con el perfil.")

        profile = _load_authorized_profile(supabase, authenticated_user_id)

        st.session_state["user"] = {
            "id": authenticated_user_id,
            "email": getattr(auth_user, "email", None)
            or cached_user.get("email", "")
        }
        st.session_state["profile"] = profile
        return True

    except Exception as error:
        print(f"PRI: sesión rechazada durante la revalidación: {error}")
        _invalidate_session(supabase)
        return False


def logout():
    supabase = get_supabase_client()
    _invalidate_session(supabase)
