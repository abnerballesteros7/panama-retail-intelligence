"""Organization-level PRI module entitlements.

Entitlements are resolved through the authenticated Supabase client and are
separate from role permissions. Any lookup failure disables the optional
module (fail closed).
"""
from __future__ import annotations

from typing import Any

MODULE_KEYS = {"retail_core", "foodtrace", "pri_intelligence"}
MODULE_LABELS = {
    "retail_core": "PRI Retail",
    "foodtrace": "PRI FoodTrace",
    "pri_intelligence": "PRI Intelligence",
}


class ModuleEntitlementError(RuntimeError):
    """Raised when module entitlements cannot be safely resolved."""


def load_organization_modules(supabase: Any, organization_ids: list[int]) -> dict[str, set[str]]:
    """Return enabled module keys indexed by organization ID string."""
    if not organization_ids:
        return {}
    try:
        response = (
            supabase.table("organization_modules")
            .select("organization_id, module_key, is_enabled")
            .in_("organization_id", sorted({int(value) for value in organization_ids}))
            .execute()
        )
        rows = getattr(response, "data", None)
        if not isinstance(rows, list):
            raise ModuleEntitlementError("Respuesta de módulos no válida.")
    except ModuleEntitlementError:
        raise
    except Exception as exc:
        raise ModuleEntitlementError("No se pudieron verificar los módulos habilitados.") from exc

    enabled: dict[str, set[str]] = {str(value): set() for value in organization_ids}
    for row in rows:
        if not isinstance(row, dict):
            raise ModuleEntitlementError("Registro de módulo no válido.")
        org_id = str(row.get("organization_id"))
        module_key = row.get("module_key")
        if org_id not in enabled or module_key not in MODULE_KEYS:
            raise ModuleEntitlementError("La configuración de módulos contiene datos no válidos.")
        if row.get("is_enabled") is True:
            enabled[org_id].add(module_key)
    return enabled


def modules_enabled_for_scope(
    modules_by_organization: dict[str, set[str]],
    organization_ids: list[int],
) -> set[str]:
    """Expose only modules enabled in every organization in the selected scope."""
    if not organization_ids:
        return set()
    scopes = [modules_by_organization.get(str(value), set()) for value in organization_ids]
    return set.intersection(*(set(value) for value in scopes)) if scopes else set()
