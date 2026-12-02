"""Code-owned capability registry for the PRI AI cognitive core.

Capabilities are registered by trusted application code only. Model output may
select a registered name and provide validated arguments; it cannot register
handlers, import modules, choose permissions, or execute arbitrary code.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from types import MappingProxyType
from typing import Any, Callable, Mapping

from .security import (
    AuthorizationError,
    get_current_principal,
    require_permission,
    require_super_admin,
)

_HANDLER = Callable[..., Any]
_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
_ALLOWED_SCOPES = frozenset({"branch", "organization", "global"})
_ALLOWED_TYPES = frozenset({"string", "integer", "number", "boolean"})


class CapabilityError(RuntimeError):
    """Raised when a capability is unknown, invalid, or not executable."""


@dataclass(frozen=True)
class CapabilitySpec:
    """Immutable contract for one capability registered by trusted code."""

    name: str
    description: str
    scope: str
    handler: _HANDLER
    permission: str | None = None
    required_arguments: tuple[str, ...] = ()
    argument_types: Mapping[str, str] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not _NAME_PATTERN.fullmatch(self.name):
            raise ValueError("El nombre de la capacidad no es válido.")
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError("La capacidad requiere una descripción.")
        if self.scope not in _ALLOWED_SCOPES:
            raise ValueError("El alcance de la capacidad no es válido.")
        if not callable(self.handler):
            raise ValueError("La capacidad requiere un handler interno ejecutable.")
        if self.scope == "global":
            if self.permission is not None:
                raise ValueError("Las capacidades globales usan el guard de Super Admin.")
        elif not isinstance(self.permission, str) or not self.permission.strip():
            raise ValueError("La capacidad requiere un permiso explícito.")
        types = dict(self.argument_types or {})
        if any(
            not isinstance(key, str) or not key.strip() or value not in _ALLOWED_TYPES
            for key, value in types.items()
        ):
            raise ValueError("El esquema de argumentos contiene tipos no permitidos.")
        required = tuple(self.required_arguments)
        if len(set(required)) != len(required) or any(
            key not in types for key in required
        ):
            raise ValueError("Los argumentos requeridos no coinciden con el esquema.")
        object.__setattr__(self, "required_arguments", required)
        object.__setattr__(self, "argument_types", MappingProxyType(types))


class CapabilityRegistry:
    """In-memory registry populated exclusively by trusted Python code."""

    def __init__(self) -> None:
        self._capabilities: dict[str, CapabilitySpec] = {}

    def register(self, spec: CapabilitySpec) -> None:
        if not isinstance(spec, CapabilitySpec):
            raise TypeError("Solo se pueden registrar CapabilitySpec.")
        if spec.name in self._capabilities:
            raise CapabilityError(f"La capacidad '{spec.name}' ya está registrada.")
        self._capabilities[spec.name] = spec

    def get(self, name: str) -> CapabilitySpec:
        if not isinstance(name, str) or name not in self._capabilities:
            raise CapabilityError("La capacidad solicitada no está disponible.")
        return self._capabilities[name]

    def describe(self) -> tuple[dict[str, Any], ...]:
        """Return safe metadata only; never expose handlers or Python internals."""
        return tuple(
            {
                "name": spec.name,
                "description": spec.description,
                "scope": spec.scope,
                "permission": spec.permission,
                "required_arguments": list(spec.required_arguments),
                "argument_types": dict(spec.argument_types),
            }
            for spec in sorted(
                self._capabilities.values(), key=lambda item: item.name
            )
        )

    def execute(
        self,
        supabase: Any,
        name: str,
        arguments: Any = None,
    ) -> Any:
        """Re-authenticate, validate scope and arguments, then call a trusted handler."""
        spec = self.get(name)
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            raise CapabilityError("Los argumentos deben ser un objeto.")
        if set(arguments) - set(spec.argument_types):
            raise CapabilityError("La capacidad recibió argumentos no permitidos.")
        missing = set(spec.required_arguments) - set(arguments)
        if missing:
            raise CapabilityError(
                "Faltan argumentos requeridos: " + ", ".join(sorted(missing))
            )

        clean_arguments = dict(arguments)
        for key, value in clean_arguments.items():
            expected = spec.argument_types[key]
            if expected == "string":
                valid = isinstance(value, str)
            elif expected == "integer":
                valid = isinstance(value, int) and not isinstance(value, bool)
            elif expected == "number":
                valid = (
                    isinstance(value, (int, float))
                    and not isinstance(value, bool)
                )
            else:
                valid = isinstance(value, bool)
            if not valid:
                raise CapabilityError(
                    f"El argumento '{key}' no cumple el tipo requerido."
                )

        try:
            principal = get_current_principal(supabase)
            if spec.scope == "global":
                require_super_admin(principal)
            else:
                scope_key = f"{spec.scope}_id"
                scope_id = clean_arguments.get(scope_key)
                if isinstance(scope_id, bool) or not isinstance(
                    scope_id, (int, str)
                ) or not str(scope_id).strip():
                    raise CapabilityError(
                        f"La capacidad requiere un {scope_key} válido."
                    )
                require_permission(
                    principal,
                    spec.permission,
                    **{scope_key: scope_id},
                )
        except AuthorizationError:
            raise
        except CapabilityError:
            raise
        except Exception as exc:
            raise CapabilityError(
                "No se pudo validar la identidad y el alcance de la capacidad."
            ) from exc

        try:
            return spec.handler(
                supabase=supabase,
                principal=principal,
                arguments=clean_arguments,
            )
        except AuthorizationError:
            raise
        except Exception as exc:
            raise CapabilityError(
                "La capacidad no pudo completar su ejecución."
            ) from exc


CAPABILITY_REGISTRY = CapabilityRegistry()


def _read_forecast_evaluation_artifacts(
    *, supabase: Any, principal: dict, arguments: dict
) -> dict[str, Any]:
    """Read immutable evaluation evidence inside one authorized branch."""
    branch_id = arguments.get("branch_id")
    if isinstance(branch_id, bool) or not isinstance(branch_id, int) or branch_id <= 0:
        raise CapabilityError("branch_id debe ser un entero positivo.")

    branch = next(
        (
            item for item in principal.get("branches", [])
            if isinstance(item, dict)
            and item.get("id") == branch_id
            and item.get("is_active") is True
        ),
        None,
    )
    if branch is None:
        raise AuthorizationError(
            "No tienes acceso a esa sucursal o no está disponible."
        )

    product_id = arguments.get("product_id")
    if product_id is not None and (
        isinstance(product_id, bool)
        or not isinstance(product_id, int)
        or product_id <= 0
    ):
        raise CapabilityError("product_id debe ser un entero positivo.")

    limit = arguments.get("limit", 10)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
        raise CapabilityError("limit debe estar entre 1 y 50.")

    query = (
        supabase.table("intelligence_evaluation_artifacts")
        .select(
            "id, supermarket_id, product_id, artifact_schema, "
            "dataset_fingerprint, evaluation_fingerprint, result_fingerprint, "
            "artifact_fingerprint, selected_model, horizon_days, metrics, "
            "artifact_payload, provenance_status, identifier_trust, "
            "source_revision, dependency_lock_sha256, runtime_python, "
            "container_image_digest, created_at"
        )
        .eq("supermarket_id", branch_id)
    )
    if product_id is not None:
        query = query.eq("product_id", product_id)

    try:
        response = query.order("created_at", desc=True).limit(limit).execute()
    except Exception as exc:
        raise CapabilityError(
            "No se pudieron consultar las evaluaciones de esa sucursal."
        ) from exc

    rows = getattr(response, "data", None)
    if not isinstance(rows, list):
        raise CapabilityError("Supabase devolvió evaluaciones en un formato no válido.")

    # Defense in depth in addition to the exact-branch permission check and RLS.
    safe_rows = [
        row for row in rows
        if isinstance(row, dict)
        and row.get("supermarket_id") == branch_id
        and (product_id is None or row.get("product_id") == product_id)
    ]
    return {
        "status": "found" if safe_rows else "no_evaluations",
        "branch": {
            "id": branch_id,
            "name": branch.get("name") or f"Sucursal {branch_id}",
            "organization_id": branch.get("organization_id"),
        },
        "product_id": product_id,
        "count": len(safe_rows),
        "evaluations": safe_rows,
        "read_only": True,
        "limitations": [
            "La huella identifica el contenido; no autentica la fuente POS/ERP.",
            "La procedencia declarada no se verifica de forma independiente.",
            "Una evaluación experimental no constituye precisión comercial validada.",
        ],
    }


CAPABILITY_REGISTRY.register(
    CapabilitySpec(
        name="read_forecast_evaluation_artifacts",
        description=(
            "Consulta artefactos inmutables de evaluación de pronósticos "
            "en una sucursal autorizada. Solo lectura."
        ),
        scope="branch",
        permission="intelligence.evaluations.read",
        handler=_read_forecast_evaluation_artifacts,
        required_arguments=("branch_id",),
        argument_types={
            "branch_id": "integer",
            "product_id": "integer",
            "limit": "integer",
        },
    )
)


def execute_capability(
    supabase: Any,
    name: str,
    arguments: Any = None,
) -> Any:
    """Execute a capability from the application-owned default registry."""
    return CAPABILITY_REGISTRY.execute(supabase, name, arguments)
