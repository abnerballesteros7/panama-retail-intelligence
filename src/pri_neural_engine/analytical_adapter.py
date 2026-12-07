"""Bridge offline Neural Engine experiments into PRI AI Core contracts.

This adapter is a pure transformation layer. It does not authenticate,
authorize, query Supabase, persist artifacts, or promote a model.
"""
from __future__ import annotations

from datetime import date, timedelta
import math
import re
from typing import Any

from src.pri_ai_core.contracts import (
    AnalyticalModel,
    AnalyticalPeriod,
    AnalyticalResult,
    AnalyticalScope,
    DataProvenance,
)


def build_demand_training_analytical_result(
    experiment: dict[str, Any],
    *,
    organization_id: int | str,
) -> AnalyticalResult:
    """Wrap an offline demand experiment as explicitly experimental evidence.

    Organization scope must be supplied by a trusted backend caller. The
    experiment's own caller-supplied IDs never establish authorization.
    Synthetic and unverified data remain classified as such.
    """
    if not isinstance(experiment, dict):
        raise ValueError("experiment debe ser un objeto.")
    metadata = experiment.get("experiment")
    dataset = experiment.get("dataset")
    scope = experiment.get("scope")
    evaluation = experiment.get("evaluation")
    forecast = experiment.get("forecast")
    artifact = experiment.get("model_artifact")
    if not all(isinstance(item, dict) for item in (
        metadata, dataset, scope, evaluation, forecast, artifact
    )):
        raise ValueError("El experimento no contiene todos los bloques requeridos.")

    if isinstance(organization_id, bool) or not (
        isinstance(organization_id, int) and organization_id > 0
        or isinstance(organization_id, str) and organization_id.strip()
    ):
        raise ValueError("organization_id debe proceder de un contexto confiable.")

    branch_id = scope.get("branch_id")
    product_id = scope.get("product_id")
    for value, name in ((branch_id, "branch_id"), (product_id, "product_id")):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{name} debe ser un entero positivo.")

    end_date_raw = dataset.get("end_date")
    try:
        last_day = date.fromisoformat(end_date_raw)
    except (TypeError, ValueError):
        raise ValueError("dataset.end_date debe usar YYYY-MM-DD.") from None
    if last_day.isoformat() != end_date_raw:
        raise ValueError("dataset.end_date debe usar YYYY-MM-DD.")

    horizon = forecast.get("horizon_days")
    units = forecast.get("units")
    if isinstance(horizon, bool) or not isinstance(horizon, int) or horizon not in (7, 14):
        raise ValueError("forecast.horizon_days debe ser 7 o 14.")
    if not isinstance(units, list) or len(units) != horizon:
        raise ValueError("El pronóstico no coincide con el horizonte declarado.")

    dated_forecast = []
    for offset, value in enumerate(units, start=1):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("El pronóstico contiene unidades no numéricas.")
        if not math.isfinite(float(value)) or value < 0:
            raise ValueError("El pronóstico debe contener unidades finitas y no negativas.")
        dated_forecast.append({
            "sale_date": (last_day + timedelta(days=offset)).isoformat(),
            "units": float(value),
        })

    validation = evaluation.get("validation", {})
    holdout = evaluation.get("final_holdout", {})
    selected_model = evaluation.get("selected_model_from_validation")
    model_version = metadata.get("model_version")
    if not isinstance(model_version, str) or not model_version.strip():
        raise ValueError("experiment.model_version no está definido.")
    if selected_model not in (model_version, "seasonal_naive_7"):
        raise ValueError("El modelo seleccionado no está reconocido.")
    if evaluation.get("forecast_horizon_evaluated_on_holdout") is not True:
        raise ValueError("Falta la evaluación multidiaria del horizonte en holdout.")
    horizon_backtest = evaluation.get("final_holdout_horizon_backtest")
    if (
        not isinstance(horizon_backtest, dict)
        or horizon_backtest.get("horizon_days") != horizon
        or horizon_backtest.get("protocol") != "non_overlapping_rolling_origin_recursive_forecast"
        or isinstance(horizon_backtest.get("origins_count"), bool)
        or not isinstance(horizon_backtest.get("origins_count"), int)
        or horizon_backtest.get("origins_count") < 1
        or isinstance(horizon_backtest.get("scored_observations"), bool)
        or not isinstance(horizon_backtest.get("scored_observations"), int)
        or horizon_backtest.get("scored_observations") < horizon
    ):
        raise ValueError("La evaluación multidiaria no coincide con el horizonte o está incompleta.")
    if not isinstance(validation, dict) or not isinstance(holdout, dict):
        raise ValueError("Faltan métricas temporales de evaluación.")
    selected_validation = validation.get(
        "neural_mlp" if selected_model == metadata.get("model_version")
        else "seasonal_naive_7", {}
    )
    selected_holdout = holdout.get(
        "neural_mlp" if selected_model == model_version
        else "seasonal_naive_7", {}
    )
    selected_horizon_holdout = horizon_backtest.get(
        "neural_mlp" if selected_model == model_version else "seasonal_naive_7", {}
    )
    if not all(isinstance(item, dict) for item in (
        selected_validation, selected_holdout, selected_horizon_holdout
    )):
        raise ValueError("Las métricas del modelo seleccionado no son válidas.")
    metric_names = ("mae", "rmse", "wape")
    for metrics in (selected_validation, selected_holdout, selected_horizon_holdout):
        for metric_name in metric_names:
            metric = metrics.get(metric_name)
            if metric is not None and (
                isinstance(metric, bool)
                or not isinstance(metric, (int, float))
                or not math.isfinite(float(metric))
                or metric < 0
            ):
                raise ValueError(f"La métrica {metric_name} debe ser finita y no negativa.")

    classification = metadata.get("data_classification")
    if classification == "synthetic_demo":
        provenance_class = "synthetic"
    else:
        provenance_class = "caller_supplied_not_verified"

    fingerprint = dataset.get("fingerprint", {})
    artifact_hash = artifact.get("sha256")
    if not isinstance(fingerprint, dict) or not isinstance(fingerprint.get("value"), str):
        raise ValueError("Falta la huella del dataset.")
    if not re.fullmatch(r"[0-9a-f]{64}", fingerprint["value"]):
        raise ValueError("La huella SHA-256 del dataset no es válida.")
    if not isinstance(artifact_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", artifact_hash):
        raise ValueError("La huella SHA-256 del artefacto no es válida.")
    is_neural_selected = selected_model == metadata.get("model_version")
    selected_version = (
        model_version if is_neural_selected else "seasonal_naive_7_v1"
    )

    return AnalyticalResult(
        capability="train_product_demand_candidate",
        status="experimental",
        scope=AnalyticalScope(
            scope_type="branch",
            organization_id=organization_id,
            branch_id=branch_id,
            product_id=product_id,
        ),
        period=AnalyticalPeriod(
            start_date=dated_forecast[0]["sale_date"],
            end_date=dated_forecast[-1]["sale_date"],
            observation_count=horizon,
        ),
        unit="units",
        model=AnalyticalModel(
            name=str(selected_model or "unknown"),
            version=selected_version,
            evaluation_method="chronological_70_15_15_with_recursive_horizon_holdout",
            evaluation_metrics={
                "validation_mae": selected_validation.get("mae"),
                "holdout_mae": selected_holdout.get("mae"),
                "holdout_rmse": selected_holdout.get("rmse"),
                "holdout_wape": selected_holdout.get("wape"),
                "horizon_holdout_mae": selected_horizon_holdout.get("mae"),
                "horizon_holdout_rmse": selected_horizon_holdout.get("rmse"),
                "horizon_holdout_wape": selected_horizon_holdout.get("wape"),
            },
        ),
        provenance=DataProvenance(
            source="offline_demand_training_experiment",
            classification=provenance_class,
        ),
        payload={
            "forecast": dated_forecast,
            "horizon_days": horizon,
            "selected_model": selected_model,
            "dataset_fingerprint_sha256": fingerprint["value"],
            "artifact_sha256": artifact_hash if is_neural_selected else None,
            "candidate_mlp_artifact_sha256": artifact_hash,
            "candidate_activation": "not_approved",
            "final_holdout": holdout,
            "final_holdout_horizon_backtest": horizon_backtest,
        },
        warnings=tuple([
            "Resultado experimental; no es una predicción comercial aprobada.",
            "La procedencia y autorización del dataset no se verifican en este adaptador.",
            "El artefacto no se activa ni se persiste en producción.",
        ]),
    )
