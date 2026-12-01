"""Provider-agnostic calendar and historical assortment evidence contracts.

Pure Python only. Dates are explicit evidence supplied by an authorized caller;
this module never infers store opening days or product lifecycle from current flags.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any


class CalendarEvidenceError(ValueError):
    """Raised when calendar or assortment evidence is invalid or contradictory."""


def _parse_date(value: Any, field: str) -> date:
    if isinstance(value, datetime):
        raise CalendarEvidenceError(f"{field} debe ser una fecha sin hora.")
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise CalendarEvidenceError(f"{field} debe usar YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise CalendarEvidenceError(f"{field} debe usar YYYY-MM-DD.") from None
    if parsed.isoformat() != value:
        raise CalendarEvidenceError(f"{field} debe usar YYYY-MM-DD.")
    return parsed


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CalendarEvidenceError(f"{field} debe identificar la fuente de evidencia.")
    return value.strip()


def _boolean(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise CalendarEvidenceError(f"{field} debe ser booleano.")
    return value


def _date_list(values: Any, field: str) -> list[date]:
    if not isinstance(values, (list, tuple, set)) or isinstance(values, (str, bytes)):
        raise CalendarEvidenceError(f"{field} debe ser una colección de fechas.")
    parsed = [_parse_date(item, field) for item in values]
    if len(parsed) != len(set(parsed)):
        raise CalendarEvidenceError(f"{field} contiene fechas duplicadas.")
    return sorted(parsed)


def build_calendar_assortment_contract(
    *,
    start_date: Any,
    end_date: Any,
    operating_dates: Any,
    calendar_source: str,
    calendar_complete: bool,
    assortment_coverage_start: Any,
    assortment_coverage_end: Any,
    active_periods: list[dict[str, Any]],
    assortment_source: str,
    assortment_complete: bool,
) -> dict[str, Any]:
    """Normalize explicit operating days and date-bounded assortment evidence.

    All date ranges are inclusive. operating_dates must enumerate expected
    sales-reporting days; closed days are omitted explicitly by the source.
    active_periods use inclusive start_date/end_date; a null end_date means
    the product remains active through the end of the requested period.

    A date outside assortment evidence coverage is unknown_assortment;
    it is never silently treated as not_assorted. Evidence is caller-supplied
    and is not independently verified by this pure module.
    """
    start = _parse_date(start_date, "start_date")
    end = _parse_date(end_date, "end_date")
    if start > end:
        raise CalendarEvidenceError("start_date no puede ser posterior a end_date.")

    calendar_label = _required_text(calendar_source, "calendar_source")
    assortment_label = _required_text(assortment_source, "assortment_source")
    calendar_is_complete = _boolean(calendar_complete, "calendar_complete")
    assortment_is_complete = _boolean(assortment_complete, "assortment_complete")

    operating = _date_list(operating_dates, "operating_dates")
    if not operating:
        raise CalendarEvidenceError("operating_dates no puede estar vacío.")
    if any(day < start or day > end for day in operating):
        raise CalendarEvidenceError("operating_dates contiene fechas fuera del período solicitado.")

    coverage_start = _parse_date(assortment_coverage_start, "assortment_coverage_start")
    coverage_end = _parse_date(assortment_coverage_end, "assortment_coverage_end")
    if coverage_start > coverage_end:
        raise CalendarEvidenceError("La cobertura histórica de surtido tiene un rango invertido.")
    if coverage_start < start or coverage_end > end:
        raise CalendarEvidenceError("La cobertura histórica de surtido debe quedar dentro del período solicitado.")

    if not isinstance(active_periods, list):
        raise CalendarEvidenceError("active_periods debe ser una lista.")

    normalized_periods: list[tuple[date, date]] = []
    for index, period in enumerate(active_periods):
        if not isinstance(period, dict) or "start_date" not in period:
            raise CalendarEvidenceError(f"El período de surtido {index + 1} no es válido.")
        period_start = _parse_date(period["start_date"], f"active_periods[{index}].start_date")
        raw_end = period.get("end_date")
        period_end = coverage_end if raw_end is None else _parse_date(raw_end, f"active_periods[{index}].end_date")
        if period_start > period_end:
            raise CalendarEvidenceError(f"El período de surtido {index + 1} tiene fechas invertidas.")
        if period_start < coverage_start or period_end > coverage_end:
            raise CalendarEvidenceError(f"El período de surtido {index + 1} excede la cobertura histórica declarada.")
        normalized_periods.append((period_start, period_end))

    normalized_periods.sort()
    for previous, current in zip(normalized_periods, normalized_periods[1:]):
        if current[0] <= previous[1]:
            raise CalendarEvidenceError("Los períodos de surtido de un producto no pueden solaparse.")

    active = {
        day for day in operating
        if any(period_start <= day <= period_end for period_start, period_end in normalized_periods)
    }
    known = {day for day in operating if coverage_start <= day <= coverage_end}
    not_assorted = known - active
    unknown = set(operating) - known

    daily = []
    for day in operating:
        if day in active:
            status = "assorted"
        elif day in not_assorted:
            status = "not_assorted"
        else:
            status = "unknown_assortment"
        daily.append({"date": day.isoformat(), "status": status})

    complete = calendar_is_complete and assortment_is_complete and not unknown
    return {
        "status": "complete" if complete else "incomplete_evidence",
        "forecast_eligible": complete,
        "evidence_classification": "caller_supplied_not_verified",
        "period": {"start_date": start.isoformat(), "end_date": end.isoformat()},
        "calendar": {
            "source": calendar_label,
            "complete": calendar_is_complete,
            "operating_days": len(operating),
            "operating_dates": [day.isoformat() for day in operating],
        },
        "assortment": {
            "source": assortment_label,
            "complete": assortment_is_complete,
            "coverage_start": coverage_start.isoformat(),
            "coverage_end": coverage_end.isoformat(),
            "active_periods": [
                {"start_date": period_start.isoformat(), "end_date": period_end.isoformat()}
                for period_start, period_end in normalized_periods
            ],
            "counts": {
                "assorted": len(active),
                "not_assorted": len(not_assorted),
                "unknown_assortment": len(unknown),
            },
            "daily": daily,
        },
        "warnings": [
            "El calendario enumera explícitamente días esperados de operación; no se infieren días laborables ni feriados.",
            "La ausencia de evidencia histórica de surtido se clasifica como unknown_assortment, no como not_assorted.",
            "created_at e is_active actuales no demuestran por sí solos el historial de surtido.",
            "La evidencia suministrada por el caller no ha sido verificada contra una fuente externa.",
        ],
    }
