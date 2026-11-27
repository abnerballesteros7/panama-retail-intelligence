"""Security boundary for PRI AI.

All reads use the caller's authenticated Supabase client and remain subject
to PostgreSQL RLS. This module never creates or uses a service-role client.
"""
from __future__ import annotations

from typing import Any


class AuthorizationError(PermissionError):
    """Raised when a PRI AI request has no valid authenticated authorization."""


ROLE_LABELS = {
    "super_admin": "Super Admin",
    "owner": "Owner",
    "manager": "Manager",
    "analyst": "Analyst",
    "employee": "Employee",
}


def _rows(response: Any) -> list[dict]:
    data = getattr(response, "data", None)
    return data if isinstance(data, list) else []


def _one(response: Any) -> dict:
    data = getattr(response, "data", None)
    return data if isinstance(data, dict) else {}


def get_current_principal(supabase) -> dict:
    """Resolve the authenticated user and their current, RLS-visible scope.

    The identity comes from Supabase Auth, not Streamlit session-state values.
    Memberships, branches and role permissions are read with the same
    authenticated client that belongs to the current request.
    """
    try:
        auth_response = supabase.auth.get_user()
        auth_user = getattr(auth_response, "user", None)
        user_id = str(getattr(auth_user, "id", "") or "")
        email = str(getattr(auth_user, "email", "") or "")
    except Exception as exc:
        raise AuthorizationError("No existe una sesión autenticada válida.") from exc

    if not user_id:
        raise AuthorizationError("No existe una sesión autenticada válida.")

    try:
        profile_response = (
            supabase.table("profiles")
            .select("id, full_name, role, is_active")
            .eq("id", user_id)
            .single()
            .execute()
        )
        profile = _one(profile_response)
    except Exception as exc:
        raise AuthorizationError("No se pudo verificar el perfil de PRI.") from exc

    if not profile or str(profile.get("id")) != user_id:
        raise AuthorizationError("El usuario no tiene un perfil válido en PRI.")
    if profile.get("is_active") is not True:
        raise AuthorizationError("La cuenta de PRI está inactiva.")

    platform_role = str(profile.get("role") or "").strip().lower()
    if platform_role not in ROLE_LABELS:
        raise AuthorizationError("La cuenta tiene un rol de plataforma no válido.")

    principal = {
        "user_id": user_id,
        "email": email,
        "full_name": profile.get("full_name") or "Usuario PRI",
        "platform_role": platform_role,
        "role_label": ROLE_LABELS[platform_role],
        "is_super_admin": platform_role == "super_admin",
        "organizations": [],
        "branches": [],
        "permissions_by_branch": {},
        "permissions_by_organization": {},
    }

    if principal["is_super_admin"]:
        try:
            principal["organizations"] = _rows(
                supabase.table("organizations")
                .select("id, name, is_active")
                .order("id")
                .execute()
            )
            principal["branches"] = _rows(
                supabase.table("Supermarkets")
                .select("id, name, organization_id, is_active")
                .order("id")
                .execute()
            )
        except Exception as exc:
            raise AuthorizationError(
                "No se pudo verificar el alcance global de Super Admin."
            ) from exc
        return principal

    try:
        memberships = _rows(
            supabase.table("organization_members")
            .select("organization_id, role_id")
            .eq("user_id", user_id)
            .eq("is_active", True)
            .execute()
        )
    except Exception as exc:
        raise AuthorizationError("No se pudieron verificar tus membresías.") from exc

    if not memberships:
        raise AuthorizationError("No tienes una membresía activa en PRI.")

    organization_ids = sorted({
        row.get("organization_id")
        for row in memberships
        if row.get("organization_id") is not None
    })
    role_ids = sorted({
        row.get("role_id")
        for row in memberships
        if row.get("role_id") is not None
    })
    if not organization_ids or not role_ids:
        raise AuthorizationError("Tu membresía no tiene un rol organizacional válido.")

    try:
        organizations = _rows(
            supabase.table("organizations")
            .select("id, name, is_active")
            .in_("id", organization_ids)
            .execute()
        )
        roles = _rows(
            supabase.table("roles")
            .select("id, organization_id, name, slug")
            .in_("id", role_ids)
            .execute()
        )
        branches = _rows(
            supabase.table("Supermarkets")
            .select("id, name, organization_id, is_active")
            .eq("is_active", True)
            .in_("organization_id", organization_ids)
            .execute()
        )
    except Exception as exc:
        raise AuthorizationError(
            "No se pudo verificar el alcance de tu organización y sucursales."
        ) from exc

    role_by_id = {row.get("id"): row for row in roles}
    role_by_org = {
        row.get("organization_id"): role_by_id.get(row.get("role_id"))
        for row in memberships
    }

    principal["organizations"] = organizations
    principal["branches"] = branches

    try:
        role_permissions = _rows(
            supabase.table("role_permissions")
            .select("role_id, permission_id")
            .in_("role_id", role_ids)
            .execute()
        )
        permission_ids = sorted({
            row.get("permission_id")
            for row in role_permissions
            if row.get("permission_id") is not None
        })
        permission_rows = []
        if permission_ids:
            permission_rows = _rows(
                supabase.table("permissions")
                .select("id, permission_key")
                .in_("id", permission_ids)
                .execute()
            )
    except Exception as exc:
        raise AuthorizationError("No se pudieron verificar tus permisos.") from exc

    key_by_permission_id = {
        row.get("id"): row.get("permission_key")
        for row in permission_rows
        if row.get("permission_key")
    }
    keys_by_role: dict[Any, set[str]] = {}
    for row in role_permissions:
        key = key_by_permission_id.get(row.get("permission_id"))
        if key:
            keys_by_role.setdefault(row.get("role_id"), set()).add(key)

    for organization in organizations:
        org_id = organization.get("id")
        role = role_by_org.get(org_id)
        principal["permissions_by_organization"][str(org_id)] = sorted(
            keys_by_role.get(role.get("id"), set()) if role else set()
        )

    for branch in branches:
        org_id = branch.get("organization_id")
        role = role_by_org.get(org_id)
        principal["permissions_by_branch"][str(branch.get("id"))] = sorted(
            keys_by_role.get(role.get("id"), set()) if role else set()
        )

    return principal


def has_permission(
    principal: dict,
    permission_key: str,
    *,
    branch_id: int | str | None = None,
    organization_id: int | str | None = None,
) -> bool:
    """Check a permission within a branch or organization visible to principal."""
    if not isinstance(principal, dict) or not permission_key:
        return False

    if principal.get("is_super_admin") is True:
        return True

    if branch_id is not None:
        branch_key = str(branch_id)
        visible_branch_ids = {
            str(branch.get("id")) for branch in principal.get("branches", [])
        }
        if branch_key not in visible_branch_ids:
            return False
        return permission_key in principal.get(
            "permissions_by_branch", {}
        ).get(branch_key, [])

    if organization_id is not None:
        organization_key = str(organization_id)
        visible_organization_ids = {
            str(org.get("id")) for org in principal.get("organizations", [])
        }
        if organization_key not in visible_organization_ids:
            return False
        return permission_key in principal.get(
            "permissions_by_organization", {}
        ).get(organization_key, [])

    return False


def require_permission(
    principal: dict,
    permission_key: str,
    *,
    branch_id: int | str | None = None,
    organization_id: int | str | None = None,
) -> None:
    """Raise instead of allowing a tool to continue without authorization."""
    if not has_permission(
        principal,
        permission_key,
        branch_id=branch_id,
        organization_id=organization_id,
    ):
        raise AuthorizationError(
            f"No tienes permiso para ejecutar esta operación: {permission_key}."
        )


def require_super_admin(principal: dict) -> None:
    """Guard platform-wide account and configuration administration."""
    if not isinstance(principal, dict) or principal.get("is_super_admin") is not True:
        raise AuthorizationError(
            "Esta operación está reservada exclusivamente al Super Admin."
        )
