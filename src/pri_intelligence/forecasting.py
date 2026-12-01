"""Experimental, deterministic demand-forecasting baselines for PRI.

This module is deliberately pure Python: it performs no database access,
network calls, model-provider calls, or writes. The caller must supply one
already-authorized product/branch series with an explicit, complete daily
calendar. Missing dates are rejected rather than silently interpreted as
zero sales.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from hashlib import sha256
import json
import re
from math import isfinite
from statistics import fmean
from typing import Any


BACKTEST_TRAINING_DAYS = 14
BACKTEST_HORIZON_DAYS = 7
FINAL_HOLDOUT_DAYS = 7
MINIMUM_SELECTION_FOLDS = 3
MINIMUM_HISTORY_DAYS = (
    BACKTEST_TRAINING_DAYS
    + BACKTEST_HORIZON_DAYS * MINIMUM_SELECTION_FOLDS
    + FINAL_HOLDOUT_DAYS
)
TREND_WINDOW_DAYS = 28
ALLOWED_FORECAST_HORIZONS = {7, 14}
MODEL_ORDER = (
    "seasonal_naive_7",
    "moving_average_7",
    "naive_last",
    "linear_trend_28",
)
FORECAST_ENGINE_ID = "pri_deterministic_baselines"
FORECAST_ENGINE_VERSION = "1"
FORECAST_SELECTION_METRIC = "mae"


class ForecastInputError(ValueError):
    """Raised when a daily product/branch series is invalid or incomplete."""


def _positive_id(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ForecastInputError(f"{field} debe ser un entero positivo.")
    return value


def _parse_day(value: Any) -> date:
    # datetime subclasses date, so reject it explicitly before accepting date.
    if isinstance(value, datetime):
        raise ForecastInputError("sale_date debe ser una fecha diaria sin hora.")
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise ForecastInputError("sale_date debe usar el formato YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ForecastInputError("sale_date debe usar el formato YYYY-MM-DD.") from None
    if parsed.isoformat() != value:
        raise ForecastInputError("sale_date debe usar el formato YYYY-MM-DD.")
    return parsed


def _nonnegative_units(value: Any) -> float:
    if isinstance(value, bool):
        raise ForecastInputError("units_sold debe ser un número finito no negativo.")
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ForecastInputError("units_sold debe ser un número finito no negativo.") from None
    if not isfinite(parsed) or parsed < 0:
        raise ForecastInputError("units_sold debe ser un número finito no negativo.")
    return parsed


def _normalize_series(rows: Any) -> tuple[int, int, list[tuple[date, float]]]:
    if not isinstance(rows, list) or not rows:
        raise ForecastInputError("Debes proporcionar una lista diaria no vacía.")

    normalized: list[tuple[date, float]] = []
    branch_ids: set[int] = set()
    product_ids: set[int] = set()
    seen_dates: set[date] = set()

    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ForecastInputError(f"La fila {index + 1} no es válida.")
        missing = {"branch_id", "product_id", "sale_date", "units_sold"} - set(row)
        if missing:
            raise ForecastInputError(
                f"La fila {index + 1} no contiene todos los campos requeridos."
            )
        branch_ids.add(_positive_id(row["branch_id"], "branch_id"))
        product_ids.add(_positive_id(row["product_id"], "product_id"))
        day = _parse_day(row["sale_date"])
        units = _nonnegative_units(row["units_sold"])
        if day in seen_dates:
            raise ForecastInputError("La serie contiene fechas duplicadas.")
        seen_dates.add(day)
        normalized.append((day, units))

    if len(branch_ids) != 1 or len(product_ids) != 1:
        raise ForecastInputError(
            "La serie debe corresponder a una sola sucursal y un solo producto."
        )

    normalized.sort(key=lambda item: item[0])
    for previous, current in zip(normalized, normalized[1:]):
        if current[0] - previous[0] != timedelta(days=1):
            raise ForecastInputError(
                "La serie tiene días faltantes; no se asumirán como cero ventas."
            )

    if len(normalized) < MINIMUM_HISTORY_DAYS:
        raise ForecastInputError(
            f"Se requieren al menos {MINIMUM_HISTORY_DAYS} días consecutivos "
            "para selección temporal y holdout independiente."
        )

    return next(iter(branch_ids)), next(iter(product_ids)), normalized


def _dataset_fingerprint(
    branch_id: int,
    product_id: int,
    normalized: list[tuple[date, float]],
) -> dict[str, str]:
    """Return a stable digest for the normalized series, not source authentication."""
    canonical_payload = {
        "schema": "pri_forecast_daily_series_v1",
        "branch_id": branch_id,
        "product_id": product_id,
        "records": [[day.isoformat(), units.hex()] for day, units in normalized],
    }
    canonical_bytes = json.dumps(
        canonical_payload, ensure_ascii=True, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return {
        "algorithm": "sha256",
        "canonicalization": "pri_forecast_daily_series_v1",
        "value": sha256(canonical_bytes).hexdigest(),
    }


def _evaluation_manifest(
    dataset_fingerprint: dict[str, str],
    horizon_days: int,
) -> tuple[dict[str, Any], dict[str, str]]:
    """Describe and fingerprint the complete deterministic evaluation contract."""
    manifest = {
        "schema": "pri_forecast_evaluation_v1",
        "engine": {
            "id": FORECAST_ENGINE_ID,
            "version": FORECAST_ENGINE_VERSION,
        },
        "dataset_fingerprint": dataset_fingerprint["value"],
        "horizon_days": horizon_days,
        "model_order": list(MODEL_ORDER),
        "selection_metric": FORECAST_SELECTION_METRIC,
        "selection_method": "rolling_origin_with_final_holdout",
        "temporal_validation": {
            "minimum_training_days": BACKTEST_TRAINING_DAYS,
            "selection_fold_horizon_days": BACKTEST_HORIZON_DAYS,
            "minimum_selection_folds": MINIMUM_SELECTION_FOLDS,
            "final_holdout_days": FINAL_HOLDOUT_DAYS,
        },
        "trend_window_days": TREND_WINDOW_DAYS,
    }
    canonical_bytes = json.dumps(
        manifest, ensure_ascii=True, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    fingerprint = {
        "algorithm": "sha256",
        "canonicalization": "pri_forecast_evaluation_v1",
        "value": sha256(canonical_bytes).hexdigest(),
    }
    return manifest, fingerprint



BUILD_PROVENANCE_FIELDS = {
    "source_revision": r"^[0-9a-fA-F]{40}([0-9a-fA-F]{24})?$",
    "dependency_lock_sha256": r"^[0-9a-fA-F]{64}$",
    "dependency_manifest_sha256": r"^[0-9a-fA-F]{64}$",
    "runtime_image_digest": r"^sha256:[0-9a-fA-F]{64}$",
    "python_version": r"^[0-9]+\\.[0-9]+\\.[0-9]+([+.-][A-Za-z0-9.-]+)?$",
}


def _artifact_provenance(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize explicit build metadata without pretending to verify its claims."""
    if metadata is None:
        metadata = {}
    if not isinstance(metadata, dict):
        raise ForecastInputError("build_provenance debe ser un objeto.")
    unknown = set(metadata) - set(BUILD_PROVENANCE_FIELDS)
    if unknown:
        raise ForecastInputError("build_provenance contiene campos no admitidos.")

    normalized: dict[str, str] = {}
    for field, pattern in BUILD_PROVENANCE_FIELDS.items():
        value = metadata.get(field)
        if value is None:
            normalized[field] = "unknown"
            continue
        if not isinstance(value, str) or not re.fullmatch(pattern, value):
            raise ForecastInputError(f"{field} no tiene un formato válido.")
        normalized[field] = value.lower() if field != "python_version" else value

    known = [value for value in normalized.values() if value != "unknown"]
    return {
        "schema": "pri_forecast_build_provenance_v1",
        "status": "partially_declared" if known else "unknown",
        "claims_verified": False,
        "attestation": "none",
        "metadata_source": "caller_supplied_unverified",
        **normalized,
    }


def _result_fingerprint(result: dict[str, Any]) -> dict[str, str]:
    """Fingerprint the deterministic evaluation output, excluding this digest."""
    canonical_payload = {
        "schema": "pri_forecast_result_v1",
        "dataset_fingerprint": result["dataset_fingerprint"]["value"],
        "evaluation_fingerprint": result["evaluation_fingerprint"]["value"],
        "history": result["history"],
        "horizon_days": result["horizon_days"],
        "selected_model": result["selected_model"],
        "backtest": result["backtest"],
        "forecast": result["forecast"],
        "build_provenance": result["build_provenance"],
    }
    canonical_bytes = json.dumps(
        canonical_payload, ensure_ascii=True, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return {
        "algorithm": "sha256",
        "canonicalization": "pri_forecast_result_v1",
        "value": sha256(canonical_bytes).hexdigest(),
    }


def _linear_trend(training_values: list[float], horizon: int) -> list[float]:
    """Fit a least-squares line to recent history and extrapolate nonnegative units."""
    window = training_values[-TREND_WINDOW_DAYS:]
    count = len(window)
    mean_x = (count - 1) / 2
    mean_y = fmean(window)
    denominator = sum((index - mean_x) ** 2 for index in range(count))

    if denominator == 0:
        return [max(0.0, mean_y)] * horizon

    slope = sum(
        (index - mean_x) * (value - mean_y)
        for index, value in enumerate(window)
    ) / denominator

    return [
        max(0.0, mean_y + slope * ((count - 1 + offset) - mean_x))
        for offset in range(1, horizon + 1)
    ]


def _predict(model: str, training_values: list[float], horizon: int) -> list[float]:
    if model == "naive_last":
        return [training_values[-1]] * horizon
    if model == "moving_average_7":
        average = fmean(training_values[-7:])
        return [average] * horizon
    if model == "seasonal_naive_7":
        last_week = training_values[-7:]
        return [last_week[index % 7] for index in range(horizon)]
    if model == "linear_trend_28":
        return _linear_trend(training_values, horizon)
    raise ForecastInputError("Modelo baseline no reconocido.")


def _error_metrics(actual: list[float], predicted: list[float]) -> dict[str, Any]:
    """Summarize accuracy and signed forecast bias over the same observations."""
    if not actual or len(actual) != len(predicted):
        raise ForecastInputError("No se pueden calcular métricas con períodos vacíos o desiguales.")
    errors = [prediction - observed for observed, prediction in zip(actual, predicted)]
    absolute_errors = [abs(error) for error in errors]
    actual_total = sum(actual)
    wape = sum(absolute_errors) / actual_total if actual_total > 0 else None
    bias = fmean(errors)
    bias_pct = sum(errors) / actual_total if actual_total > 0 else None
    return {
        "mae": round(fmean(absolute_errors), 4),
        "wape": round(wape, 6) if wape is not None else None,
        "bias_units_per_day": round(bias, 4),
        "bias_pct": round(bias_pct, 6) if bias_pct is not None else None,
        "observations": len(actual),
    }


def _backtest(values: list[float]) -> dict[str, dict[str, Any]]:
    totals = {model: {"actual": [], "predicted": []} for model in MODEL_ORDER}
    last_origin = len(values) - BACKTEST_HORIZON_DAYS

    for origin in range(BACKTEST_TRAINING_DAYS, last_origin + 1, BACKTEST_HORIZON_DAYS):
        training = values[:origin]
        actual = values[origin:origin + BACKTEST_HORIZON_DAYS]
        for model in MODEL_ORDER:
            predicted = _predict(model, training, BACKTEST_HORIZON_DAYS)
            totals[model]["actual"].extend(actual)
            totals[model]["predicted"].extend(predicted)

    results = {}
    for model in MODEL_ORDER:
        results[model] = _error_metrics(
            totals[model]["actual"],
            totals[model]["predicted"],
        )
        results[model]["backtest_folds"] = (
            len(totals[model]["actual"]) // BACKTEST_HORIZON_DAYS
        )
    return results


def forecast_product_demand(\n    rows: list[dict[str, Any]],\n    horizon_days: int = 7,\n    *,\n    build_provenance: dict[str, Any] | None = None,\n) -> dict[str, Any]:
    """Forecast one product/branch with temporal model selection and final holdout.

    The final seven observed days are held out from model selection. The winner
    is selected only on earlier rolling-origin folds, then evaluated once on
    the untouched final period. The selected model is refit on all supplied
    history only for the future forecast.
    """
    if (
        isinstance(horizon_days, bool)
        or not isinstance(horizon_days, int)
        or horizon_days not in ALLOWED_FORECAST_HORIZONS
    ):
        raise ForecastInputError("horizon_days debe ser 7 o 14.")

    provenance = _artifact_provenance(build_provenance)\n    branch_id, product_id, normalized = _normalize_series(rows)
    dates = [item[0] for item in normalized]
    values = [item[1] for item in normalized]

    selection_values = values[:-FINAL_HOLDOUT_DAYS]
    holdout_actual = values[-FINAL_HOLDOUT_DAYS:]
    selection_metrics = _backtest(selection_values)
    selected_model = min(
        MODEL_ORDER,
        key=lambda model: (selection_metrics[model]["mae"], MODEL_ORDER.index(model)),
    )
    holdout_predictions = {
        model: _predict(model, selection_values, FINAL_HOLDOUT_DAYS)
        for model in MODEL_ORDER
    }
    holdout_metrics = {
        model: _error_metrics(holdout_actual, holdout_predictions[model])
        for model in MODEL_ORDER
    }

    predictions = _predict(selected_model, values, horizon_days)
    last_day = dates[-1]
    holdout_start = dates[-FINAL_HOLDOUT_DAYS]
    dataset_fingerprint = _dataset_fingerprint(branch_id, product_id, normalized)
    evaluation_manifest, evaluation_fingerprint = _evaluation_manifest(
        dataset_fingerprint, horizon_days
    )

    result = {
        "status": "experimental_baseline",
        "data_classification": "caller_supplied_not_verified",
        "branch_id": branch_id,
        "product_id": product_id,
        "history": {
            "start_date": dates[0].isoformat(),
            "end_date": last_day.isoformat(),
            "days": len(values),
        },
        "horizon_days": horizon_days,
        "dataset_fingerprint": dataset_fingerprint,
        "evaluation_manifest": evaluation_manifest,
        "evaluation_fingerprint": evaluation_fingerprint,
        "build_provenance": provenance,
        "selected_model": selected_model,
        "backtest": {
            "method": "rolling_origin_with_final_holdout",
            "training_minimum_days": BACKTEST_TRAINING_DAYS,
            "evaluation_horizon_days": BACKTEST_HORIZON_DAYS,
            "selection_period": {
                "end_date": (holdout_start - timedelta(days=1)).isoformat(),
                "models": selection_metrics,
            },
            "final_holdout": {
                "training_end_date": (holdout_start - timedelta(days=1)).isoformat(),
                "evaluation_start_date": holdout_start.isoformat(),
                "evaluation_end_date": dates[-1].isoformat(),
                "selected_model": selected_model,
                "models": holdout_metrics,
            },
        },
        "forecast": [
            {
                "sale_date": (last_day + timedelta(days=offset + 1)).isoformat(),
                "predicted_units": round(max(0.0, value), 3),
            }
            for offset, value in enumerate(predictions)
        ],
        "limitations": [
            "Prototipo experimental; no integrado con Supabase ni PRI AI.",
            "La serie debe tener días consecutivos explícitos; los días faltantes no se convierten en cero.",
            "El modelo se selecciona con backtesting anterior al holdout final independiente.",
            "No incorpora promociones, precios, feriados, devoluciones ni quiebres de stock.",
            "No es una recomendación automática de compra o reposición.",
            "La evaluación sintética no demuestra precisión comercial.",
            "El SHA-256 identifica la serie normalizada; no autentica el POS/ERP ni demuestra veracidad o integridad de origen.",
        ],
    }
    result["result_fingerprint"] = _result_fingerprint(result)
    return result
