"""Provider-neutral contracts for analytical engines inside PRI AI Core.

These objects carry validated evidence from internal engines to the cognitive
layer. They perform no I/O and never grant data access or authorization.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from math import isfinite
from types import MappingProxyType
from typing import Any, Mapping


_ALLOWED_STATUSES = frozenset({"success", "experimental", "insufficient_data"})
_ALLOWED_SCOPE_TYPES = frozenset({"branch", "organization", "global"})
_ALLOWED_DATA_CLASSES = frozenset({
    "tenant_authorized",
    "caller_supplied_not_verified",
    "synthetic",
    "public",
    "authorized_global",
})


class AnalyticalResultError(ValueError):
    """Raised when an analytical result does not satisfy the shared contract."""


def _validate_date(value: str, field: str) -> None:
    if not isinstance(value, str):
        raise AnalyticalResultError(f"{field} debe ser una fecha ISO YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise AnalyticalResultError(
            f"{field} debe ser una fecha ISO YYYY-MM-DD."
        ) from None
    if parsed.isoformat() != value:
        raise AnalyticalResultError(f"{field} debe ser una fecha ISO YYYY-MM-DD.")


def _positive_identifier(value: int | str | None, field: str) -> None:
    if isinstance(value, bool) or value is None:
        raise AnalyticalResultError(f"{field} debe ser un identificador positivo.")
    if isinstance(value, int):
        valid = value > 0
    elif isinstance(value, str):
        valid = bool(value.strip())
    else:
        valid = False
    if not valid:
        raise AnalyticalResultError(f"{field} debe ser un identificador positivo.")


def _freeze_json(value: Any, path: str = "payload") -> Any:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not isfinite(value):
            raise AnalyticalResultError(f"{path} contiene un número no finito.")
        return value
    if isinstance(value, list) or isinstance(value, tuple):
        return tuple(_freeze_json(item, f"{path}[]") for item in value)
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise AnalyticalResultError(f"{path} debe usar claves de texto.")
        return MappingProxyType({
            key: _freeze_json(item, f"{path}.{key}")
            for key, item in value.items()
        })
    raise AnalyticalResultError(
        f"{path} contiene un tipo no serializable: {type(value).__name__}."
    )


def _thaw_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw_json(item) for item in value]
    return value


@dataclass(frozen=True)
class AnalyticalScope:
    """Tenant and entity scope attached to an analytical result."""

    scope_type: str
    organization_id: int | str | None = None
    branch_id: int | str | None = None
    product_id: int | str | None = None

    def __post_init__(self) -> None:
        if self.scope_type not in _ALLOWED_SCOPE_TYPES:
            raise AnalyticalResultError("El tipo de alcance no es válido.")
        if self.scope_type == "branch" and self.branch_id is None:
            raise AnalyticalResultError("El alcance de sucursal requiere branch_id.")
        if self.scope_type in {"organization", "branch"} and self.organization_id is None:
            raise AnalyticalResultError(
                "El alcance tenant requiere organization_id."
            )
        for field in ("organization_id", "branch_id", "product_id"):
            value = getattr(self, field)
            if value is not None:
                _positive_identifier(value, field)
        if self.scope_type == "global" and (
            self.organization_id is not None or self.branch_id is not None
        ):
            raise AnalyticalResultError(
                "Un resultado global no puede declarar tenant o sucursal."
            )


@dataclass(frozen=True)
class AnalyticalPeriod:
    """Observed or forecast period and its explicit temporal coverage."""

    start_date: str
    end_date: str
    observation_count: int

    def __post_init__(self) -> None:
        _validate_date(self.start_date, "start_date")
        _validate_date(self.end_date, "end_date")
        if date.fromisoformat(self.start_date) > date.fromisoformat(self.end_date):
            raise AnalyticalResultError("start_date no puede ser posterior a end_date.")
        if (
            isinstance(self.observation_count, bool)
            or not isinstance(self.observation_count, int)
            or self.observation_count < 0
        ):
            raise AnalyticalResultError("observation_count debe ser entero no negativo.")


@dataclass(frozen=True)
class AnalyticalModel:
    """Model identity and evaluation evidence; not a claim of production accuracy."""

    name: str
    version: str
    evaluation_method: str | None = None
    evaluation_metrics: Mapping[str, int | float | None] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise AnalyticalResultError("El modelo requiere un nombre.")
        if not isinstance(self.version, str) or not self.version.strip():
            raise AnalyticalResultError("El modelo requiere una versión.")
        metrics = dict(self.evaluation_metrics or {})
        for key, value in metrics.items():
            if not isinstance(key, str) or not key.strip():
                raise AnalyticalResultError("Las métricas requieren nombres válidos.")
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or (isinstance(value, float) and not isfinite(value))
            ):
                raise AnalyticalResultError(
                    f"La métrica '{key}' debe ser numérica, finita o null."
                )
        object.__setattr__(self, "evaluation_metrics", MappingProxyType(metrics))


@dataclass(frozen=True)
class DataProvenance:
    """Origin and authorization classification for the data used."""

    source: str
    classification: str
    authorization_reference: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.source, str) or not self.source.strip():
            raise AnalyticalResultError("La procedencia requiere una fuente.")
        if self.classification not in _ALLOWED_DATA_CLASSES:
            raise AnalyticalResultError("La clasificación de datos no es válida.")
        if self.classification in {"tenant_authorized", "authorized_global"}:
            if not self.authorization_reference:
                raise AnalyticalResultError(
                    "Los datos autorizados requieren una referencia de autorización."
                )


@dataclass(frozen=True)
class AnalyticalResult:
    """Immutable, provider-neutral evidence envelope returned by an engine."""

    capability: str
    status: str
    scope: AnalyticalScope
    period: AnalyticalPeriod
    unit: str
    model: AnalyticalModel
    provenance: DataProvenance
    payload: Mapping[str, Any]
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.capability, str) or not self.capability.strip():
            raise AnalyticalResultError("El resultado requiere una capacidad.")
        if self.status not in _ALLOWED_STATUSES:
            raise AnalyticalResultError("El estado del resultado no es válido.")
        if not isinstance(self.scope, AnalyticalScope):
            raise AnalyticalResultError("El resultado requiere un alcance validado.")
        if not isinstance(self.period, AnalyticalPeriod):
            raise AnalyticalResultError("El resultado requiere un período validado.")
        if not isinstance(self.model, AnalyticalModel):
            raise AnalyticalResultError("El resultado requiere metadatos de modelo.")
        if not isinstance(self.provenance, DataProvenance):
            raise AnalyticalResultError("El resultado requiere procedencia.")
        if not isinstance(self.unit, str) or not self.unit.strip():
            raise AnalyticalResultError("El resultado requiere una unidad explícita.")
        if not isinstance(self.payload, dict):
            raise AnalyticalResultError("payload debe ser un objeto.")
        if not isinstance(self.warnings, (tuple, list)) or any(
            not isinstance(item, str) or not item.strip()
            for item in self.warnings
        ):
            raise AnalyticalResultError("warnings debe contener textos no vacíos.")
        object.__setattr__(self, "payload", _freeze_json(self.payload))
        object.__setattr__(self, "warnings", tuple(self.warnings))

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible copy suitable for controlled presentation."""
        return {
            "capability": self.capability,
            "status": self.status,
            "scope": {
                "scope_type": self.scope.scope_type,
                "organization_id": self.scope.organization_id,
                "branch_id": self.scope.branch_id,
                "product_id": self.scope.product_id,
            },
            "period": {
                "start_date": self.period.start_date,
                "end_date": self.period.end_date,
                "observation_count": self.period.observation_count,
            },
            "unit": self.unit,
            "model": {
                "name": self.model.name,
                "version": self.model.version,
                "evaluation_method": self.model.evaluation_method,
                "evaluation_metrics": dict(self.model.evaluation_metrics),
            },
            "provenance": {
                "source": self.provenance.source,
                "classification": self.provenance.classification,
                "authorization_reference": self.provenance.authorization_reference,
            },
            "payload": _thaw_json(self.payload),
            "warnings": list(self.warnings),
        }
