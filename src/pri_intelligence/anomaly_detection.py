"""Conservative, deterministic anomaly detection for observed daily sales."""

from __future__ import annotations

from datetime import date
from math import isfinite
from statistics import median
from typing import Any


MIN_BASELINE_DAYS = 7
MAX_BASELINE_DAYS = 14
MIN_RELATIVE_DEVIATION = 0.30


class SalesAnomalyInputError(ValueError):
    """Raised when daily sales observations cannot be analyzed safely."""


def detect_sales_anomalies(
    observations: list[dict[str, Any]],
    *,
    min_baseline_days: int = MIN_BASELINE_DAYS,
) -> dict[str, Any]:
    """Detect unusual daily unit changes against preceding observed days only.

    Missing calendar dates are never synthesized as zero. Each candidate day is
    compared with up to 14 preceding observed days, requiring at least seven.
    A robust median/MAD threshold and a 30% minimum relative deviation reduce
    sensitivity to isolated noisy records. This is a screening signal, not a
    causal diagnosis or forecast.
    """
    if not isinstance(observations, list):
        raise SalesAnomalyInputError("observations debe ser una lista.")
    if (
        isinstance(min_baseline_days, bool)
        or not isinstance(min_baseline_days, int)
        or min_baseline_days < 3
        or min_baseline_days > MAX_BASELINE_DAYS
    ):
        raise SalesAnomalyInputError("min_baseline_days debe estar entre 3 y 14.")

    by_day: dict[str, float] = {}
    for index, item in enumerate(observations):
        if not isinstance(item, dict):
            raise SalesAnomalyInputError(f"La observación {index + 1} no es válida.")
        raw_day = item.get("date")
        try:
            day = date.fromisoformat(raw_day)
        except (TypeError, ValueError) as exc:
            raise SalesAnomalyInputError(
                f"La fecha de la observación {index + 1} no es válida."
            ) from exc
        value = item.get("units_sold")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SalesAnomalyInputError("units_sold debe ser numérico.")
        if not isfinite(float(value)):
            raise SalesAnomalyInputError("units_sold debe ser un número finito.")
        if value < 0:
            raise SalesAnomalyInputError("units_sold no puede ser negativo.")
        key = day.isoformat()
        if key in by_day:
            raise SalesAnomalyInputError("Hay más de una observación por fecha.")
        by_day[key] = float(value)

    ordered = sorted(by_day.items())
    anomalies = []
    insufficient = 0
    for index, (day, actual) in enumerate(ordered):
        history = [value for _, value in ordered[max(0, index - MAX_BASELINE_DAYS):index]]
        if len(history) < min_baseline_days:
            insufficient += 1
            continue
        baseline = median(history)
        deviations = [abs(value - baseline) for value in history]
        mad = median(deviations)
        robust_sigma = 1.4826 * mad
        threshold = max(
            baseline * MIN_RELATIVE_DEVIATION,
            robust_sigma * 3.0,
            1.0,
        )
        delta = actual - baseline
        if abs(delta) < threshold:
            continue
        if baseline == 0:
            # A positive value after an all-zero baseline is a signal, but a
            # percentage change would be undefined and is intentionally omitted.
            relative_change = None
        else:
            relative_change = (delta / baseline) * 100.0
        anomalies.append({
            "date": day,
            "type": "spike" if delta > 0 else "drop",
            "severity": "high" if abs(delta) >= max(threshold * 2, baseline * 0.75) else "moderate",
            "actual_units": actual,
            "baseline_units": float(baseline),
            "difference_units": float(delta),
            "relative_change_percent": (
                round(relative_change, 2) if relative_change is not None else None
            ),
            "baseline_observations": len(history),
            "threshold_units": round(float(threshold), 4),
        })

    return {
        "method": "preceding_observed_days_median_mad",
        "minimum_baseline_days": min_baseline_days,
        "maximum_baseline_days": MAX_BASELINE_DAYS,
        "relative_deviation_floor_percent": MIN_RELATIVE_DEVIATION * 100,
        "observed_days": len(ordered),
        "analyzed_days": max(0, len(ordered) - min_baseline_days),
        "days_without_sufficient_history": insufficient,
        "anomalies": anomalies,
        "limitations": [
            "Solo se comparan días con registros explícitos; fechas ausentes no se convierten en cero.",
            "Las alertas señalan variaciones estadísticas, no explican su causa.",
            "No se ajusta por promociones, festivos, cambios de precio ni quiebres de stock.",
            "Se requiere validar la integridad y procedencia de los datos antes de decisiones operativas.",
        ],
    }
