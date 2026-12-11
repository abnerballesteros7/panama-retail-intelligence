"""Context Engine for PRI AI.

Transforms a verified Security Engine principal into a compact, structured
context for the assistant. This module does not authenticate users, query the
database, or grant permissions. Authorization remains the responsibility of
the Security Engine and the database's RLS policies.
"""
from __future__ import annotations

from typing import Any


CONTEXT_SCHEMA_VERSION = "1.0"

ROLE_LABELS = {
    "super_admin": "Super Admin",
    "owner": "Owner",
    "manager": "Manager",
    "analyst": "Analyst",
    "employee": "Employee",
}


def _as_list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _permission_map(principal: dict, key: str) -> dict[str, list[str]]:
    """Return a normalized copy of a permission map without changing grants."""
    source = principal.get(key)
    if not isinstance(source, dict):
        return {}

    normalized = {}
    for scope_id, permissions in source.items():
        if not isinstance(permissions, (list, tuple, set)):
            continue
        normalized[str(scope_id)] = sorted({
            str(permission).strip()
            for permission in permissions
            if isinstance(permission, str) and permission.strip()
        })
    return normalized


def build_pri_ai_context(principal: dict) -> dict:
    """Build a safe assistant context from a principal already verified by security.

    The returned data is descriptive context only. Never use this payload as
    the authorization decision for a database operation or tool execution.
    Call require_permission()/require_super_admin() immediately before every
    protected operation.
    """
    if not isinstance(principal, dict):
        raise ValueError("PRI AI requiere un principal verificado.")

    user_id = str(principal.get("user_id") or "").strip()
    platform_role = str(principal.get("platform_role") or "").strip().lower()
    if not user_id or platform_role not in ROLE_LABELS:
        raise ValueError("El principal de PRI AI está incompleto o no es válido.")

    is_super_admin = principal.get("is_super_admin") is True
    if is_super_admin != (platform_role == "super_admin"):
        raise ValueError("La identidad y el alcance de PRI AI no coinciden.")

    organizations = []
    active_organization_ids = set()
    for item in _as_list(principal.get("organizations")):
        if not isinstance(item, dict) or item.get("is_active") is not True:
            continue
        org_id = item.get("id")
        if org_id is None:
            continue
        org_key = str(org_id)
        active_organization_ids.add(org_key)
        organizations.append({
            "id": org_id,
            "name": str(item.get("name") or f"Organización {org_id}"),
            "is_active": True,
        })

    branches = []
    for item in _as_list(principal.get("branches")):
        if not isinstance(item, dict) or item.get("is_active") is not True:
            continue
        branch_id = item.get("id")
        organization_id = item.get("organization_id")
        if branch_id is None or organization_id is None:
            continue
        if str(organization_id) not in active_organization_ids:
            continue
        branches.append({
            "id": branch_id,
            "id": branch_id,
            "name": str(item.get("name") or f"Sucursal {branch_id}"),
            "organization_id": organization_id,
            "organization_name": next(
                (
                    org["name"] for org in organizations
                    if str(org["id"]) == str(organization_id)
                ),
                "Organización",
            ),
            "is_active": True,
        })

    organization_roles = []
    for item in _as_list(principal.get("organization_roles")):
        if not isinstance(item, dict):
            continue
        organization_id = item.get("organization_id")
        if organization_id is None or str(organization_id) not in active_organization_ids:
            continue
        organization_roles.append({
            "organization_id": organization_id,
            "organization_name": str(
                item.get("organization_name") or f"Organización {organization_id}"
            ),
            "role_id": item.get("role_id"),
            "role_name": str(item.get("role_name") or "Rol"),
            "role_slug": str(item.get("role_slug") or "").strip().lower(),
        })

    permissions_by_branch = _permission_map(
        principal, "permissions_by_branch"
    )
    permissions_by_organization = _permission_map(
        principal, "permissions_by_organization"
    )

    # Only expose permissions for scopes that survived the active-scope filter.
    visible_branch_ids = {str(branch["id"]) for branch in branches}
    visible_org_ids = {str(org["id"]) for org in organizations}
    permissions_by_branch = {
        scope_id: permissions
        for scope_id, permissions in permissions_by_branch.items()
        if scope_id in visible_branch_ids
    }
    permissions_by_organization = {
        scope_id: permissions
        for scope_id, permissions in permissions_by_organization.items()
        if scope_id in visible_org_ids
    }

    permission_keys = sorted({
        permission
        for values in permissions_by_branch.values()
        for permission in values
    } | {
        permission
        for values in permissions_by_organization.values()
        for permission in values
    })

    return {
        "schema_version": CONTEXT_SCHEMA_VERSION,
        "identity": {
            "user_id": user_id,
            "name": str(principal.get("full_name") or "Usuario PRI"),
            "email": str(principal.get("email") or ""),
            "platform_role": platform_role,
            "role_label": ROLE_LABELS[platform_role],
            "is_super_admin": is_super_admin,
            "organization_roles": organization_roles,
        },
        "access": {
            "scope": "global" if is_super_admin else "organization",
            "organization_count": len(organizations),
            "branch_count": len(branches),
            "organization_ids": sorted(visible_org_ids),
            "branch_ids": sorted(visible_branch_ids),
        },
        "organizations": organizations,
        "branches": branches,
        "organization_roles": organization_roles,
        "permissions": {
            "by_organization": permissions_by_organization,
            "by_branch": permissions_by_branch,
            "available_keys": permission_keys,
        },
        "security_notice": (
            "Este contexto es informativo. No concede permisos. "
            "Toda herramienta debe volver a validar la autorización "
            "con el Security Engine y respetar RLS antes de operar."
        ),
    }


def get_context_summary(context: dict) -> str:
    """Create a concise Spanish summary suitable for a model system context."""
    if not isinstance(context, dict):
        raise ValueError("El contexto de PRI AI no es válido.")

    identity = context.get("identity") or {}
    access = context.get("access") or {}
    role_label = str(identity.get("role_label") or "Usuario")
    name = str(identity.get("name") or "Usuario PRI")
    scope = "global" if access.get("scope") == "global" else "limitado a sus organizaciones autorizadas"

    organization_names = [
        str(item.get("name"))
        for item in _as_list(context.get("organizations"))
        if isinstance(item, dict) and item.get("name")
    ]
    branch_names = [
        f"{item.get('name')} (branch_id={item.get('id')}, organization_id={item.get('organization_id')})"
        for item in _as_list(context.get("branches"))
        if isinstance(item, dict) and item.get("name") and item.get("id") is not None
    ]

    organizations_text = ", ".join(organization_names) or "ninguna visible"
    branches_text = ", ".join(branch_names) or "ninguna visible"
    permissions = (context.get("permissions") or {}).get("available_keys") or []
    permissions_text = ", ".join(sorted(set(permissions))) or "ninguno asignado"
    organization_roles = _as_list(
        (context.get("identity") or {}).get("organization_roles")
    )
    organization_roles_text = ", ".join(
        f"{item.get('organization_name')}: {item.get('role_name')}"
        for item in organization_roles if isinstance(item, dict)
    ) or ("Super Admin global" if identity.get("is_super_admin") else "sin rol organizacional visible")

    return (
        f"Usuario: {name}. Rol de plataforma: {role_label}. "
        f"Roles organizacionales: {organization_roles_text}. Alcance: {scope}. "
        f"Organizaciones visibles: {organizations_text}. "
        f"Sucursales visibles: {branches_text}. "
        f"Permisos declarados por Security Engine: {permissions_text}. "
        "No asumas acceso a datos que no estén en este contexto. "
        "Antes de ejecutar cualquier operación, solicita al Security Engine "
        "una nueva validación de permisos para el recurso y alcance exactos."
    )
