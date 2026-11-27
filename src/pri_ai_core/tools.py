"""PRI AI Tools Engine.

A closed, allowlisted execution layer. The model may request only registered
tools; it cannot submit SQL, table names, Python, or arbitrary functions.
Every execution resolves a fresh authenticated principal before dispatch.

This release exposes only identity/scope metadata tools. Business-data queries
and mutations remain disabled until their schemas, permission keys and RLS
behavior have dedicated tests.
"""
from __future__ import annotations

from typing import Any

from .security import (
    AuthorizationError,
    get_current_principal,
    require_permission,
    require_super_admin,
)


class ToolExecutionError(RuntimeError):
    """Raised when a requested PRI AI tool cannot be safely executed."""


MAX_ARGUMENT_KEYS = 8


def _validate_arguments(arguments: Any) -> dict:
    if arguments is None:
        return {}
    if not isinstance(arguments, dict):
        raise ToolExecutionError("Los argumentos de la herramienta no son válidos.")
    if len(arguments) > MAX_ARGUMENT_KEYS:
        raise ToolExecutionError("La herramienta recibió demasiados argumentos.")
    if any(not isinstance(key, str) for key in arguments):
        raise ToolExecutionError("Los nombres de argumentos deben ser texto.")
    return dict(arguments)


def _reject_unknown_arguments(arguments: dict, allowed: set[str]) -> None:
    unknown = set(arguments) - allowed
    if unknown:
        raise ToolExecutionError(
            "Argumentos no permitidos: " + ", ".join(sorted(unknown))
        )


def _parse_positive_id(value: Any, argument_name: str) -> int:
    """Accept a positive integer or digit-only string, never bool or float."""
    if isinstance(value, bool):
        raise ToolExecutionError(f"{argument_name} debe ser un ID positivo.")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str) and value.strip().isdigit():
        parsed = int(value.strip())
    else:
        raise ToolExecutionError(f"{argument_name} debe ser un ID positivo.")
    if parsed <= 0:
        raise ToolExecutionError(f"{argument_name} debe ser un ID positivo.")
    return parsed


def _list_organizations(principal: dict, arguments: dict) -> dict:
    _reject_unknown_arguments(arguments, set())
    organizations = [
        {
            "id": item["id"],
            "name": item.get("name") or f"Organización {item['id']}",
            "active": item.get("is_active") is True,
        }
        for item in principal.get("organizations", [])
        if isinstance(item, dict) and item.get("id") is not None
    ]
    return {"organizations": organizations, "count": len(organizations)}


def _list_branches(principal: dict, arguments: dict) -> dict:
    _reject_unknown_arguments(arguments, {"organization_id"})
    requested_org_id = arguments.get("organization_id")
    if requested_org_id is not None:
        requested_org_id = _parse_positive_id(
            requested_org_id, "organization_id"
        )

    visible_org_ids = {
        str(item.get("id"))
        for item in principal.get("organizations", [])
        if isinstance(item, dict) and item.get("id") is not None
    }
    if (
        requested_org_id is not None
        and str(requested_org_id) not in visible_org_ids
    ):
        raise AuthorizationError(
            "No tienes acceso a las sucursales de esa organización."
        )

    branches = []
    for item in principal.get("branches", []):
        if not isinstance(item, dict) or item.get("id") is None:
            continue
        if (
            requested_org_id is not None
            and str(item.get("organization_id")) != str(requested_org_id)
        ):
            continue
        branches.append({
            "id": item["id"],
            "name": item.get("name") or f"Sucursal {item['id']}",
            "organization_id": item.get("organization_id"),
            "active": item.get("is_active") is True,
        })
    return {"branches": branches, "count": len(branches)}


def _get_my_permissions(principal: dict, arguments: dict) -> dict:
    _reject_unknown_arguments(arguments, set())
    return {
        "platform_role": principal.get("platform_role"),
        "is_super_admin": principal.get("is_super_admin") is True,
        "by_organization": principal.get("permissions_by_organization", {}),
        "by_branch": principal.get("permissions_by_branch", {}),
    }


def _get_access_summary(principal: dict, arguments: dict) -> dict:
    _reject_unknown_arguments(arguments, set())
    organizations = [
        item for item in principal.get("organizations", [])
        if isinstance(item, dict)
    ]
    branches = [
        item for item in principal.get("branches", [])
        if isinstance(item, dict)
    ]
    return {
        "platform_role": principal.get("platform_role"),
        "role_label": principal.get("role_label"),
        "global_scope": principal.get("is_super_admin") is True,
        "organization_count": len(organizations),
        "active_organization_count": sum(
            item.get("is_active") is True for item in organizations
        ),
        "branch_count": len(branches),
        "active_branch_count": sum(
            item.get("is_active") is True for item in branches
        ),
    }


def _get_branch_permissions(principal: dict, arguments: dict) -> dict:
    _reject_unknown_arguments(arguments, {"branch_id"})
    if "branch_id" not in arguments:
        raise ToolExecutionError("Debes indicar branch_id.")

    branch_id = _parse_positive_id(arguments["branch_id"], "branch_id")
    branch = next(
        (
            item for item in principal.get("branches", [])
            if isinstance(item, dict)
            and str(item.get("id")) == str(branch_id)
        ),
        None,
    )
    if branch is None:
        raise AuthorizationError(
            "No tienes acceso a esa sucursal o no está disponible."
        )

    organization = next(
        (
            item for item in principal.get("organizations", [])
            if isinstance(item, dict)
            and str(item.get("id")) == str(branch.get("organization_id"))
        ),
        None,
    )
    permissions = principal.get("permissions_by_branch", {})
    return {
        "branch_id": branch_id,
        "branch_name": branch.get("name") or f"Sucursal {branch_id}",
        "organization_id": branch.get("organization_id"),
        "organization_name": (
            organization.get("name") if organization else None
        ),
        "permissions": permissions.get(str(branch_id), []),
    }


# This registry is code-owned and immutable from model/user input. Add new
# operations only after defining exact arguments, permission guards and tests.
_TOOL_REGISTRY: dict[str, dict[str, Any]] = {
    "list_accessible_organizations": {
        "description": "Lista las organizaciones visibles para la sesión actual.",
        "parameters": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "handler": _list_organizations,
        "permission": None,
        "super_admin_only": False,
    },
    "list_accessible_branches": {
        "description": "Lista sucursales visibles; opcionalmente filtra por una organización visible.",
        "parameters": {
            "type": "object",
            "properties": {
                "organization_id": {
                    "type": ["integer", "string"],
                    "description": "ID positivo de una organización visible para la sesión.",
                }
            },
            "additionalProperties": False,
        },
        "handler": _list_branches,
        "permission": None,
        "super_admin_only": False,
    },
    "get_my_permissions": {
        "description": "Devuelve los permisos verificados para las organizaciones y sucursales visibles de la sesión actual.",
        "parameters": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "handler": _get_my_permissions,
        "permission": None,
        "super_admin_only": False,
    },
    "get_access_summary": {
        "description": "Resume el rol y el alcance de organizaciones y sucursales de la sesión actual.",
        "parameters": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "handler": _get_access_summary,
        "permission": None,
        "super_admin_only": False,
    },
    "get_branch_permissions": {
        "description": "Consulta los permisos propios de una sucursal a la que la sesión actual tiene acceso.",
        "parameters": {
            "type": "object",
            "properties": {
                "branch_id": {
                    "type": ["integer", "string"],
                    "description": "ID positivo de una sucursal visible para la sesión.",
                }
            },
            "required": ["branch_id"],
            "additionalProperties": False,
        },
        "handler": _get_branch_permissions,
        "permission": None,
        "super_admin_only": False,
    },
}


def get_tool_definitions(principal: dict) -> list[dict]:
    """Return model-compatible definitions filtered for the verified principal.

    This only publishes the allowlist. execute_tool independently resolves a
    fresh principal and re-checks authorization before every execution.
    """
    if not isinstance(principal, dict):
        raise AuthorizationError("Se requiere una identidad verificada.")
    definitions = []
    for name, spec in _TOOL_REGISTRY.items():
        if (
            spec.get("super_admin_only")
            and principal.get("is_super_admin") is not True
        ):
            continue
        permission = spec.get("permission")
        if permission:
            try:
                require_permission(
                    principal, permission["key"], **permission["scope"]
                )
            except AuthorizationError:
                continue
        definitions.append({
            "type": "function",
            "function": {
                "name": name,
                "description": spec["description"],
                "parameters": spec["parameters"],
            },
        })
    return definitions


def execute_tool(
    supabase,
    tool_name: str,
    arguments: dict | None = None,
) -> dict:
    """Execute one allowlisted tool after re-authenticating the current user.

    Never pass a principal, role, organization list, or permission map from the
    model. Never execute arbitrary SQL or dynamically resolve handler names.
    """
    if not isinstance(tool_name, str) or tool_name not in _TOOL_REGISTRY:
        raise ToolExecutionError("La herramienta solicitada no está disponible.")

    safe_arguments = _validate_arguments(arguments)
    spec = _TOOL_REGISTRY[tool_name]

    # Re-fetch identity, memberships, scopes and permissions at execution time.
    principal = get_current_principal(supabase)

    if spec.get("super_admin_only"):
        require_super_admin(principal)

    permission = spec.get("permission")
    if permission:
        require_permission(
            principal,
            permission["key"],
            **permission["scope"],
        )

    try:
        result = spec["handler"](principal, safe_arguments)
    except (AuthorizationError, ToolExecutionError):
        raise
    except Exception as exc:
        raise ToolExecutionError(
            "La herramienta no pudo completar la operación."
        ) from exc

    return {
        "ok": True,
        "tool": tool_name,
        "result": result,
        "execution_scope": {
            "platform_role": principal.get("platform_role"),
        },
    }


def get_tools_engine_status() -> dict:
    """Describe actual capabilities without implying business-data access."""
    return {
        "available": True,
        "mode": "scope_metadata_only",
        "registered_tools": sorted(_TOOL_REGISTRY),
        "registered_tool_count": len(_TOOL_REGISTRY),
        "database_read_tools": 0,
        "database_write_tools": 0,
        "arbitrary_sql_enabled": False,
        "model_tool_calling_enabled": False,
    }
