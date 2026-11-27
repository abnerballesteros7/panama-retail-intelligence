"""PRI AI Tools Engine.

A closed, allowlisted execution layer. The model may request only registered
tools; it cannot submit SQL, table names, Python, or arbitrary functions.
Every execution resolves a fresh authenticated principal before dispatch.
"""
from __future__ import annotations

from typing import Any, Callable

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
    return arguments


def _reject_unknown_arguments(arguments: dict, allowed: set[str]) -> None:
    unknown = set(arguments) - allowed
    if unknown:
        raise ToolExecutionError(
            "Argumentos no permitidos: " + ", ".join(sorted(unknown))
        )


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

    visible_org_ids = {
        str(item.get("id"))
        for item in principal.get("organizations", [])
        if isinstance(item, dict) and item.get("id") is not None
    }
    if requested_org_id is not None and str(requested_org_id) not in visible_org_ids:
        raise AuthorizationError(
            "No tienes acceso a las sucursales de esa organización."
        )

    branches = []
    for item in principal.get("branches", []):
        if not isinstance(item, dict) or item.get("id") is None:
            continue
        if requested_org_id is not None and str(item.get("organization_id")) != str(requested_org_id):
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


# This registry is code-owned and immutable from model/user input. Add new
# operations here only after defining their exact argument contract and guards.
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
                    "description": "ID de una organización que ya sea visible para la sesión.",
                }
            },
            "additionalProperties": False,
        },
        "handler": _list_branches,
        "permission": None,
        "super_admin_only": False,
    },
    "get_my_permissions": {
        "description": "Devuelve los permisos que Security Engine verificó para la sesión actual.",
        "parameters": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "handler": _get_my_permissions,
        "permission": None,
        "super_admin_only": False,
    },
}


def get_tool_definitions(principal: dict) -> list[dict]:
    """Return model-compatible definitions filtered for the verified principal.

    The principal must come from get_current_principal(). This function only
    describes tools; execute_tool performs a separate fresh authorization.
    """
    if not isinstance(principal, dict):
        raise AuthorizationError("Se requiere una identidad verificada.")
    definitions = []
    for name, spec in _TOOL_REGISTRY.items():
        if spec.get("super_admin_only") and principal.get("is_super_admin") is not True:
            continue
        permission = spec.get("permission")
        if permission:
            try:
                require_permission(principal, permission["key"], **permission["scope"])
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
            "user_id": principal.get("user_id"),
            "platform_role": principal.get("platform_role"),
        },
    }


def get_tools_engine_status() -> dict:
    """Describe actual capabilities without implying database actions exist."""
    return {
        "available": True,
        "registered_tools": sorted(_TOOL_REGISTRY),
        "registered_tool_count": len(_TOOL_REGISTRY),
        "database_read_tools": 0,
        "database_write_tools": 0,
        "arbitrary_sql_enabled": False,
        "model_tool_calling_enabled": False,
    }
