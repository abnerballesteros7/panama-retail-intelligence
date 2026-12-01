"""Explicit daily coverage semantics for PRI Intelligence."""
from __future__ import annotations
from datetime import date, datetime
from math import isfinite
from typing import Any, Iterable

class CoverageInputError(ValueError):
    """Invalid or contradictory daily coverage evidence."""

def _day(value: Any, field: str) -> date:
    if isinstance(value, datetime):
        raise CoverageInputError(f"{field} debe ser una fecha sin hora.")
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise CoverageInputError(f"{field} debe usar YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise CoverageInputError(f"{field} debe usar YYYY-MM-DD.") from None
    if parsed.isoformat() != value:
        raise CoverageInputError(f"{field} debe usar YYYY-MM-DD.")
    return parsed

def _date_set(values: Iterable[Any], field: str) -> set[date]:
    if isinstance(values, (str, bytes)):
        raise CoverageInputError(f"{field} debe ser una colección de fechas.")
    try:
        return {_day(value, field) for value in values}
    except TypeError:
        raise CoverageInputError(f"{field} debe ser una colección de fechas.") from None

def _units(value: Any) -> float:
    if isinstance(value, bool):
        raise CoverageInputError("units_sold debe ser numérico, finito y no negativo.")
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError):
        raise CoverageInputError("units_sold debe ser numérico, finito y no negativo.") from None
    if not isfinite(parsed) or parsed < 0:
        raise CoverageInputError("units_sold debe ser numérico, finito y no negativo.")
    return parsed

def classify_daily_coverage(
    rows: list[dict[str, Any]], *,
    calendar_dates: Iterable[Any],
    assortment_dates: Iterable[Any],
    stockout_dates: Iterable[Any] = (),
    minimum_observations: int = 42,
) -> dict[str, Any]:
    """Classify branch calendar days for one product without inventing zeros."""
    if not isinstance(rows, list):
        raise CoverageInputError("rows debe ser una lista.")
    if isinstance(minimum_observations, bool) or not isinstance(minimum_observations, int) or minimum_observations < 1:
        raise CoverageInputError("minimum_observations debe ser un entero positivo.")
    calendar = _date_set(calendar_dates, "calendar_dates")
    assortment = _date_set(assortment_dates, "assortment_dates")
    stockouts = _date_set(stockout_dates, "stockout_dates")
    if not calendar:
        raise CoverageInputError("calendar_dates no puede estar vacío.")
    if not assortment.issubset(calendar):
        raise CoverageInputError("assortment_dates debe estar contenido en calendar_dates.")
    if not stockouts.issubset(calendar):
        raise CoverageInputError("stockout_dates debe estar contenido en calendar_dates.")

    observations: dict[date, float] = {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or "sale_date" not in row or "units_sold" not in row:
            raise CoverageInputError(f"La fila {index + 1} requiere sale_date y units_sold.")
        day = _day(row["sale_date"], f"rows[{index}].sale_date")
        if day not in calendar:
            raise CoverageInputError("Hay ventas registradas fuera del calendario esperado.")
        if day not in assortment:
            raise CoverageInputError("Hay ventas registradas cuando el producto no estaba activo.")
        if day in observations:
            raise CoverageInputError("Hay más de una observación diaria para la misma fecha.")
        observations[day] = _units(row["units_sold"])

    daily = []
    counts = {"observed_sales": 0, "confirmed_zero": 0, "missing_observation": 0, "not_assorted": 0, "possible_stockout": 0}
    for day in sorted(calendar):
        if day not in assortment:
            status, units = "not_assorted", None
        elif day in stockouts:
            status, units = "possible_stockout", observations.get(day)
        elif day not in observations:
            status, units = "missing_observation", None
        elif observations[day] == 0:
            status, units = "confirmed_zero", 0.0
        else:
            status, units = "observed_sales", observations[day]
        counts[status] += 1
        daily.append({"sale_date": day.isoformat(), "status": status, "units_sold": units})

    usable = counts["observed_sales"] + counts["confirmed_zero"]
    incomplete = counts["missing_observation"] > 0 or counts["possible_stockout"] > 0
    if usable < minimum_observations:
        overall = "insufficient_history"
    elif incomplete:
        overall = "incomplete_coverage"
    else:
        overall = "ready_for_baseline"
    return {
        "status": overall,
        "forecast_eligible": overall == "ready_for_baseline",
        "minimum_observations": minimum_observations,
        "usable_observations": usable,
        "calendar_days": len(calendar),
        "counts": counts,
        "daily": daily,
        "warnings": [
            "Una fecha sin fila no se interpreta como cero ventas.",
            "Los días con posible quiebre de stock no representan demanda plenamente observada.",
            "La elegibilidad no demuestra precisión comercial ni sustituye la autorización tenant.",
        ],
    }
