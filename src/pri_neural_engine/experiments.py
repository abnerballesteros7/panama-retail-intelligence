"""Reproducible, offline experiment harness for PRI Neural Engine.

This first foundation uses PRI's deterministic forecasting baselines. It does
not train a neural network, access customer data, call external services, or
write to Supabase. Synthetic experiments validate the experiment lifecycle,
not commercial forecast accuracy.
"""
from __future__ import annotations

from datetime import date, timedelta
from hashlib import sha256
import json
from typing import Any

from src.pri_intelligence.forecasting import forecast_product_demand


ENGINE_ID = "pri_neural_engine_experiment_harness"
ENGINE_VERSION = "0.1.0"
SYNTHETIC_SCENARIO = "steady_growth_with_weekly_pattern"


def build_synthetic_demand_series(
    *,
    start_date: str = "2026-01-01",
    branch_id: int = 900001,
    product_id: int = 900001,
    days: int = 56,
) -> list[dict[str, Any]]:
    """Build a deterministic, explicitly synthetic daily demand series."""
    if isinstance(days, bool) or not isinstance(days, int) or days < 56 or days > 366:
        raise ValueError("days debe ser un entero entre 56 y 366.")
    if isinstance(branch_id, bool) or not isinstance(branch_id, int) or branch_id <= 0:
        raise ValueError("branch_id debe ser un entero positivo.")
    if isinstance(product_id, bool) or not isinstance(product_id, int) or product_id <= 0:
        raise ValueError("product_id debe ser un entero positivo.")
    try:
        first_day = date.fromisoformat(start_date)
    except (TypeError, ValueError):
        raise ValueError("start_date debe usar YYYY-MM-DD.") from None
    if first_day.isoformat() != start_date:
        raise ValueError("start_date debe usar YYYY-MM-DD.")

    weekly_pattern = (0.0, 0.8, 1.4, 0.4, 1.8, 2.6, 1.1)
    rows = []
    for offset in range(days):
        units = 8.0 + (offset * 0.15) + weekly_pattern[offset % 7]
        rows.append({
            "branch_id": branch_id,
            "product_id": product_id,
            "sale_date": (first_day + timedelta(days=offset)).isoformat(),
            "units_sold": round(units, 3),
        })
    return rows


def _fingerprint(payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        payload,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return sha256(canonical).hexdigest()


def run_synthetic_demand_experiment(
    *,
    start_date: str = "2026-01-01",
    branch_id: int = 900001,
    product_id: int = 900001,
    days: int = 56,
    horizon_days: int = 7,
) -> dict[str, Any]:
    """Run an offline baseline experiment and return a reproducible manifest."""
    series = build_synthetic_demand_series(
        start_date=start_date,
        branch_id=branch_id,
        product_id=product_id,
        days=days,
    )
    forecast = forecast_product_demand(series, horizon_days=horizon_days)
    dataset_fingerprint = _fingerprint({
        "schema": "pri_neural_engine_synthetic_dataset_v1",
        "scenario": SYNTHETIC_SCENARIO,
        "records": series,
    })
    result = {
        "experiment": {
            "engine_id": ENGINE_ID,
            "engine_version": ENGINE_VERSION,
            "scenario": SYNTHETIC_SCENARIO,
            "data_classification": "synthetic_only",
            "training_mode": "offline",
            "uses_customer_data": False,
            "uses_network": False,
            "writes_database": False,
        },
        "dataset": {
            "classification": "synthetic_only",
            "rows": len(series),
            "start_date": series[0]["sale_date"],
            "end_date": series[-1]["sale_date"],
            "fingerprint": {
                "algorithm": "sha256",
                "value": dataset_fingerprint,
            },
        },
        "evaluation": {
            "method": forecast["backtest"]["method"],
            "selected_baseline": forecast["selected_model"],
            "selection_metrics": forecast["backtest"]["selection_period"]["models"],
            "final_holdout_metrics": forecast["backtest"]["final_holdout"]["models"],
            "horizon_days": horizon_days,
        },
        "forecast": forecast["forecast"],
        "limitations": [
            "Experimento sintético: no representa ventas reales de PRI ni de ningún cliente.",
            "Este harness no entrena redes neuronales ni utiliza PyTorch todavía.",
            "Los resultados prueban reproducibilidad técnica, no precisión comercial.",
            "No incluye promociones, precios, feriados, devoluciones ni quiebres de stock.",
        ],
    }
    result["experiment_fingerprint"] = _fingerprint(result)
    return result
