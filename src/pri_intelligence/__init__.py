"""Deterministic commercial-intelligence primitives for PRI."""

from .adapter import build_forecast_analytical_result
from .forecasting import ForecastInputError, forecast_product_demand

__all__ = [
    "ForecastInputError",
    "build_forecast_analytical_result",
    "forecast_product_demand",
]
