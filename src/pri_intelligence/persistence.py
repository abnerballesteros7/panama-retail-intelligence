"""Authenticated persistence boundary for PRI forecast evaluation artifacts.

The caller must pass the user's authenticated Supabase client. Tenant scope,
actor identity and write authorization are enforced again by PostgreSQL.
This module never creates a service-role client and never accepts an
organization ID or actor ID from its caller.
"""
from __future__ import annotations

from math import isfinite
from typing import Any

from .artifact_provenance import (
    EvaluationArtifactError,
    build_evaluation_artifact,
)
from .forecasting import ALLOWED_FORECAST_HORIZONS, MODEL_ORDER


class EvaluationArtifactPersistenceError(RuntimeError):
    """Raised when an evaluation artifact cannot be safely persisted."""


def _positive_identifier(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise EvaluationArtifactPersistenceError(
            f"{field} debe ser un entero positivo."
        )
    return value


def _validate_metrics(metrics: Any) -> dict[str, Any]:
    if not isinstance(metrics, dict):
        raise EvaluationArtifactPersistenceError(
            "La evaluación no contiene métricas válidas para persistir."
        )

    required = {
        "mae",
        "wape",
        "bias_units_per_day",
        "bias_pct",
        "observations",
    }
    if set(metrics) != required:
        raise EvaluationArtifactPersistenceError(
            "El contrato de métricas de evaluación no es válido."
        )

    for key in ("mae", "bias_units_per_day"):
        value = metrics[key]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not isfinite(value)
        ):
            raise EvaluationArtifactPersistenceError(
                "La evaluación contiene una métrica numérica inválida."
            )

    for key in ("wape", "bias_pct"):
        value = metrics[key]
        if value is not None and (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not isfinite(value)
        ):
            raise EvaluationArtifactPersistenceError(
                "La evaluación contiene una métrica porcentual inválida."
            )

    observations = metrics["observations"]
    if (
        isinstance(observations, bool)
        or not isinstance(observations, int)
        or observations <= 0
    ):
        raise EvaluationArtifactPersistenceError(
            "La evaluación debe contener observaciones positivas."
        )

    return {key: metrics[key] for key in sorted(required)}


def persist_evaluation_artifact(
    supabase: Any,
    *,
    branch_id: int,
    product_id: int,
    result: dict[str, Any],
    source_revision: str | None = None,
    dependency_lock_sha256: str | None = None,
    runtime_python: str | None = None,
    container_image_digest: str | None = None,
) -> int:
    """Persist one evaluation through the authenticated, tenant-scoped RPC.

    branch_id and product_id must match the evaluated result. The database
    independently verifies that the authenticated principal can write to the
    branch and that the product belongs to it. organization_id and created_by
    are deliberately not accepted as arguments.
    """
    branch = _positive_identifier(branch_id, "branch_id")
    product = _positive_identifier(product_id, "product_id")

    if not isinstance(result, dict):
        raise EvaluationArtifactPersistenceError(
            "El resultado de evaluación debe ser un objeto."
        )
    if result.get("status") != "experimental_baseline":
        raise EvaluationArtifactPersistenceError(
            "Solo se pueden persistir evaluaciones baseline experimentales."
        )
    if result.get("branch_id") != branch or result.get("product_id") != product:
        raise EvaluationArtifactPersistenceError(
            "La sucursal y el producto deben coincidir con el resultado evaluado."
        )

    selected_model = result.get("selected_model")
    horizon_days = result.get("horizon_days")
    if selected_model not in MODEL_ORDER:
        raise EvaluationArtifactPersistenceError(
            "El modelo seleccionado no pertenece al catálogo permitido."
        )
    if (
        isinstance(horizon_days, bool)
        or not isinstance(horizon_days, int)
        or horizon_days not in ALLOWED_FORECAST_HORIZONS
    ):
        raise EvaluationArtifactPersistenceError(
            "El horizonte de evaluación no es válido."
        )

    try:
        final_holdout = result["backtest"]["final_holdout"]
        model_metrics = final_holdout["models"][selected_model]
        metrics = _validate_metrics(model_metrics)
        artifact = build_evaluation_artifact(
            result,
            source_revision=source_revision,
            dependency_lock_sha256=dependency_lock_sha256,
            runtime_python=runtime_python,
            container_image_digest=container_image_digest,
        )
    except EvaluationArtifactError:
        raise
    except EvaluationArtifactPersistenceError:
        raise
    except (KeyError, TypeError) as exc:
        raise EvaluationArtifactPersistenceError(
            "El resultado no contiene el contrato de evaluación esperado."
        ) from exc

    params = {
        "p_supermarket_id": branch,
        "p_product_id": product,
        "p_artifact": artifact,
        "p_selected_model": selected_model,
        "p_horizon_days": horizon_days,
        "p_metrics": metrics,
    }

    try:
        response = supabase.rpc(
            "persist_intelligence_evaluation_artifact",
            params,
        ).execute()
    except Exception as exc:
        raise EvaluationArtifactPersistenceError(
            "Supabase rechazó o no pudo completar la persistencia de la evaluación."
        ) from exc

    artifact_id = getattr(response, "data", None)
    if isinstance(artifact_id, list) and len(artifact_id) == 1:
        artifact_id = artifact_id[0]
    if isinstance(artifact_id, dict):
        artifact_id = artifact_id.get(
            "persist_intelligence_evaluation_artifact"
        )

    if (
        isinstance(artifact_id, bool)
        or not isinstance(artifact_id, int)
        or artifact_id <= 0
    ):
        raise EvaluationArtifactPersistenceError(
            "La base de datos no devolvió un identificador de artefacto válido."
        )

    return artifact_id
