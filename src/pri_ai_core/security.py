"""Security boundary for PRI AI.

All reads use the caller's authenticated Supabase client and remain subject
to PostgreSQL RLS. This module never creates or uses a service-role client.
"""
from __future__ import annotations

from typing import Any

from src.db_pagination import fetch_all_pages


class AuthorizationError(PermissionError):
    """Raised when a PRI AI request has no valid authenticated authorization."""


ROLE_LABELS = {
    "super_admin": "Super Admin",
    "owner": "Owner",
    "manager": "Manager",
    "analyst": "Analyst",
    "employee": "Employee",
}

# These capabilities operate at organization scope. Every other permission
# must be checked against a specific branch to avoid accidental cross-branch
# access when a role has a permission such as sales.read or inventory.read.
ORGANIZATION_SCOPED_PERMISSION_KEYS = frozenset({
    "organization.manage",
    "branches.manage",
    "roles.manage",
})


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
        "organization_roles": [],
    }

    if principal["is_super_admin"]:
        try:
            principal["organizations"] = fetch_all_pages(
                supabase.table("organizations")
                .select("id, name, slug, contact_email, is_active")
                .order("id"),
                page_size=1000,
            )
            principal["branches"] = fetch_all_pages(
                supabase.table("Supermarkets")
                .select("id, name, organization_id, contact_email, is_active")
                .order("id"),
                page_size=1000,
            )
        except Exception as exc:
            raise AuthorizationError(
                "No se pudo verificar el alcance global de Super Admin."
            ) from exc
        return principal

    try:
        memberships = fetch_all_pages(
            supabase.table("organization_members")
            .select("organization_id, role_id")
            .eq("user_id", user_id)
            .eq("is_active", True)
            .order("organization_id")
            .order("role_id"),
            page_size=1000,
        )
    except Exception as exc:
        raise AuthorizationError("No se pudieron verificar tus membresías.") from exc

    if not memberships:
        raise AuthorizationError("No tienes una membresía activa en PRI.")

    # Fail closed if even one active membership is structurally incomplete.
    if any(
        row.get("organization_id") is None or row.get("role_id") is None
        for row in memberships
    ):
        raise AuthorizationError(
            "Una de tus membresías activas no tiene organización o rol válido."
        )

    organization_ids = sorted({
        row["organization_id"] for row in memberships
    })
    role_ids = sorted({
        row["role_id"] for row in memberships
    })

    try:
        organizations = fetch_all_pages(
            supabase.table("organizations")
            .select("id, name, slug, contact_email, is_active")
            .in_("id", organization_ids)
            .order("id"),
            page_size=1000,
        )
        roles = fetch_all_pages(
            supabase.table("roles")
            .select("id, organization_id, name, slug")
            .in_("id", role_ids)
            .order("id"),
            page_size=1000,
        )
    except Exception as exc:
        raise AuthorizationError(
            "No se pudo verificar el alcance de tu organización y tus roles."
        ) from exc

    active_organizations = [
        organization for organization in organizations
        if organization.get("is_active") is True
    ]
    active_organization_ids = {
        organization.get("id") for organization in active_organizations
    }
    role_by_id = {row.get("id"): row for row in roles}

    # Each membership must point to a role belonging to that same organization.
    for membership in memberships:
        role = role_by_id.get(membership.get("role_id"))
        if (
            role is None
            or role.get("organization_id") != membership.get("organization_id")
        ):
            raise AuthorizationError(
                "No se pudo validar la correspondencia entre tu membresía y tu rol."
            )

    active_memberships = [
        membership for membership in memberships
        if membership.get("organization_id") in active_organization_ids
    ]
    active_role_ids = sorted({
        membership["role_id"] for membership in active_memberships
    })
    active_org_ids = sorted(active_organization_ids)

    if not active_memberships:
        raise AuthorizationError("No tienes organizaciones activas en PRI.")

    role_by_org = {
        membership["organization_id"]: role_by_id[membership["role_id"]]
        for membership in active_memberships
    }
    organization_by_id = {
        organization.get("id"): organization
        for organization in active_organizations
    }
    principal["organization_roles"] = [
        {
            "organization_id": organization_id,
            "organization_name": organization_by_id.get(
                organization_id, {}
            ).get("name"),
            "role_id": role.get("id"),
            "role_name": role.get("name"),
            "role_slug": role.get("slug"),
        }
        for organization_id, role in sorted(
            role_by_org.items(), key=lambda item: str(item[0])
        )
    ]

    try:
        branches = fetch_all_pages(
            supabase.table("Supermarkets")
            .select("id, name, organization_id, contact_email, is_active")
            .eq("is_active", True)
            .in_("organization_id", active_org_ids)
            .order("id"),
            page_size=1000,
        )
        # Owners have organization-wide branch scope. Operational roles must
        # be restricted to branches explicitly assigned to this Auth user.
        owner_org_ids = {
            organization_id
            for organization_id, role in role_by_org.items()
            if role.get("slug") == "owner"
        }
        assigned_access = fetch_all_pages(
            supabase.table("user_supermarket_access")
            .select("supermarket_id")
            .eq("user_id", user_id)
            .eq("is_active", True)
            .order("supermarket_id"),
            page_size=1000,
        )
        assigned_branch_ids = {
            row.get("supermarket_id")
            for row in assigned_access
            if row.get("supermarket_id") is not None
        }
        branches = [
            branch for branch in branches
            if branch.get("organization_id") in owner_org_ids
            or branch.get("id") in assigned_branch_ids
        ]
        role_permissions = fetch_all_pages(
            supabase.table("role_permissions")
            .select("role_id, permission_id")
            .in_("role_id", active_role_ids)
            .order("role_id")
            .order("permission_id"),
            page_size=1000,
        )
        permission_ids = sorted({
            row.get("permission_id")
            for row in role_permissions
            if row.get("permission_id") is not None
        })
        permission_rows = []
        if permission_ids:
            permission_rows = fetch_all_pages(
                supabase.table("permissions")
                .select("id, permission_key")
                .in_("id", permission_ids)
                .order("id"),
                page_size=1000,
            )
    except Exception as exc:
        raise AuthorizationError("No se pudieron verificar tus permisos y sucursales.") from exc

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

    principal["organizations"] = active_organizations
    principal["branches"] = branches

    for organization in active_organizations:
        org_id = organization.get("id")
        role = role_by_org.get(org_id)
        role_keys = keys_by_role.get(role.get("id"), set()) if role else set()
        principal["permissions_by_organization"][str(org_id)] = sorted(
            role_keys.intersection(ORGANIZATION_SCOPED_PERMISSION_KEYS)
        )

    for branch in branches:
        org_id = branch.get("organization_id")
        role = role_by_org.get(org_id)
        branch_permissions = (
            keys_by_role.get(role.get("id"), set()) if role else set()
        )
        principal["permissions_by_branch"][str(branch.get("id"))] = sorted(
            branch_permissions.difference(ORGANIZATION_SCOPED_PERMISSION_KEYS)
        )

    return principal


def has_permission(
    principal: dict,
    permission_key: str,
    *,
    branch_id: int | str | None = None,
    organization_id: int | str | None = None,
) -> bool:
    """Check a permission within an authorized branch or organization scope."""
    if not isinstance(principal, dict) or not isinstance(permission_key, str):
        return False
    if not permission_key.strip():
        return False
    if branch_id is not None and organization_id is not None:
        return False

    if principal.get("is_super_admin") is True:
        return True

    if branch_id is not None:
        branch_key = str(branch_id)
        visible_branch_ids = {
            str(branch.get("id")) for branch in principal.get("branches", [])
            if isinstance(branch, dict)
        }
        if branch_key not in visible_branch_ids:
            return False
        return permission_key in principal.get(
            "permissions_by_branch", {}
        ).get(branch_key, [])

    if organization_id is not None:
        if permission_key not in ORGANIZATION_SCOPED_PERMISSION_KEYS:
            return False
        organization_key = str(organization_id)
        visible_organization_ids = {
            str(org.get("id")) for org in principal.get("organizations", [])
            if isinstance(org, dict)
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
