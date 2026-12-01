"""Coverage-gated composition of daily evidence and experimental forecasting.

Pure Python only. The caller remains responsible for tenant authorization,
source selection, and supplying trustworthy calendar, assortment, and stockout
evidence. This module never queries or writes to a database.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .coverage import classify_daily_coverage
from .forecasting import MINIMUM_HISTORY_DAYS, ForecastInputError, forecast_product_demand


def _positive_identifier(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field} debe ser un entero positivo.")
    return value


def run_covered_product_forecast(
    rows: list[dict[str, Any]],
    *,
    branch_id: int,
    product_id: int,
    calendar_dates: list[Any],
    assortment_dates: list[Any],
    stockout_dates: list[Any] | None = None,
    horizon_days: int = 7,
    minimum_observations: int = MINIMUM_HISTORY_DAYS,
) -> dict[str, Any]:
    """Classify coverage first and forecast only an eligible contiguous series.

    rows contains explicit daily observations with sale_date and units_sold.
    A missing row is never synthesized as zero. Dates outside the active
    assortment are excluded, but the remaining active dates must form one
    uninterrupted daily interval for the current baseline engine.
    """
    branch = _positive_identifier(branch_id, "branch_id")
    product = _positive_identifier(product_id, "product_id")
    if (
        isinstance(minimum_observations, bool)
        or not isinstance(minimum_observations, int)
        or minimum_observations < MINIMUM_HISTORY_DAYS
    ):
        raise ValueError(
            f"minimum_observations no puede ser menor que {MINIMUM_HISTORY_DAYS}."
        )

    coverage = classify_daily_coverage(
        rows,
        calendar_dates=calendar_dates,
        assortment_dates=assortment_dates,
        stockout_dates=stockout_dates or (),
        minimum_observations=minimum_observations,
    )
    if not coverage["forecast_eligible"]:
        return {
            "status": "not_forecastable",
            "reason": coverage["status"],
            "branch_id": branch,
            "product_id": product,
            "coverage": coverage,
            "forecast": None,
        }

    usable_days = [
        item for item in coverage["daily"]
        if item["status"] in {"observed_sales", "confirmed_zero"}
    ]
    normalized_dates = [date.fromisoformat(item["sale_date"]) for item in usable_days]
    if any(
        current - previous != timedelta(days=1)
        for previous, current in zip(normalized_dates, normalized_dates[1:])
    ):
        return {
            "status": "not_forecastable",
            "reason": "non_contiguous_assortment_or_calendar",
            "branch_id": branch,
            "product_id": product,
            "coverage": coverage,
            "forecast": None,
        }

    forecast_rows = [
        {
            "branch_id": branch,
            "product_id": product,
            "sale_date": item["sale_date"],
            "units_sold": item["units_sold"],
        }
        for item in usable_days
    ]
    forecast = forecast_product_demand(forecast_rows, horizon_days=horizon_days)
    return {
        "status": "experimental_forecast",
        "reason": None,
        "branch_id": branch,
        "product_id": product,
        "coverage": coverage,
        "forecast": forecast,
    }
