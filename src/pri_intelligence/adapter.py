"""Adapter that wraps the experimental PRI demand baseline in Core contracts.

This is a pure transformation layer. It does not authenticate users, query
Supabase, establish tenant authorization, or register a callable capability.
The caller must supply an already-authorized series and trusted organization ID.
"""
from __future__ import annotations

from typing import Any

from src.pri_ai_core.contracts import (
    AnalyticalModel,
    AnalyticalPeriod,
    AnalyticalResult,
    AnalyticalScope,
    DataProvenance,
)

from .forecasting import forecast_product_demand


def build_forecast_analytical_result(
    rows: list[dict[str, Any]],
    *,
    organization_id: int | str,
    horizon_days: int = 7,
) -> AnalyticalResult:
    """Convert a pre-authorized daily series into a typed experimental result.

    The organization identifier must be derived by a trusted backend caller,
    never copied from an LLM argument or user-controlled prompt.
    """
    forecast_result = forecast_product_demand(
        rows,
        horizon_days=horizon_days,
    )
    forecast = forecast_result["forecast"]
    final_holdout = forecast_result["backtest"]["final_holdout"]
    selected_metrics = final_holdout["models"][
        forecast_result["selected_model"]
    ]

    return AnalyticalResult(
        capability="forecast_product_demand",
        status="experimental",
        scope=AnalyticalScope(
            scope_type="branch",
            organization_id=organization_id,
            branch_id=forecast_result["branch_id"],
            product_id=forecast_result["product_id"],
        ),
        period=AnalyticalPeriod(
            start_date=forecast[0]["sale_date"],
            end_date=forecast[-1]["sale_date"],
            observation_count=len(forecast),
        ),
        unit="units",
        model=AnalyticalModel(
            name=forecast_result["selected_model"],
            version="experimental-baseline-v1",
            evaluation_method="rolling_origin_with_final_holdout",
            evaluation_metrics={
                "mae": selected_metrics["mae"],
                "wape": selected_metrics["wape"],
            },
        ),
        provenance=DataProvenance(
            source="caller_supplied_daily_series",
            classification=forecast_result["data_classification"],
        ),
        payload={
            "forecast": forecast,
            "history": forecast_result["history"],
            "horizon_days": forecast_result["horizon_days"],
            "backtest": forecast_result["backtest"],
        },
        warnings=tuple(forecast_result["limitations"]),
    )
