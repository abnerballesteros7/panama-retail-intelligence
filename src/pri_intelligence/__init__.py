"""Deterministic commercial-intelligence primitives for PRI."""

from .adapter import build_forecast_analytical_result
from .coverage import CoverageInputError, classify_daily_coverage
from .forecasting import ForecastInputError, forecast_product_demand
from .pipeline import run_calendar_assortment_forecast, run_covered_product_forecast

__all__ = [
    "CoverageInputError",
    "ForecastInputError",
    "build_forecast_analytical_result",
    "classify_daily_coverage",
    "forecast_product_demand",
    "run_calendar_assortment_forecast",
    "run_covered_product_forecast",
]
