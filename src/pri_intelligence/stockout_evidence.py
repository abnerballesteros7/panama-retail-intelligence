"""Fail-closed normalization of reviewed historical stockout evidence.

This module is deliberately pure Python: it does not access Supabase, infer
physical availability from inventory balances, or enable forecasting.
Intervals are half-open [start, end) and all timestamps are normalized to
Panama local time before daily classification.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
import re
from typing import Any, Iterable
from zoneinfo import ZoneInfo


PANAMA_TZ = ZoneInfo("America/Panama")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_INTERVAL_STATUSES = {"confirmed_stockout", "possible_stockout", "confirmed_available"}
_POINT_STATUSES = {"confirmed_stockout", "possible_stockout", "confirmed_available"}


class StockoutEvidenceError(ValueError):
    """Invalid, contradictory, or out-of-scope stockout evidence."""


def _positive_id(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise StockoutEvidenceError(f"{field} debe ser un entero positivo.")
    return value


def _day(value: Any, field: str) -> date:
    if isinstance(value, datetime):
        raise StockoutEvidenceError(f"{field} debe ser una fecha sin hora.")
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise StockoutEvidenceError(f"{field} debe usar YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise StockoutEvidenceError(f"{field} debe usar YYYY-MM-DD.") from None
    if parsed.isoformat() != value:
        raise StockoutEvidenceError(f"{field} debe usar YYYY-MM-DD.")
    return parsed


def _timestamp(value: Any, field: str) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        raw = value.strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError:
            raise StockoutEvidenceError(f"{field} debe ser una fecha-hora ISO 8601.") from None
    else:
        raise StockoutEvidenceError(f"{field} debe ser una fecha-hora ISO 8601.")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise StockoutEvidenceError(f"{field} debe incluir zona horaria explícita.")
    return parsed.astimezone(PANAMA_TZ)


def _date_collection(values: Iterable[Any], field: str) -> set[date]:
    if isinstance(values, (str, bytes)):
        raise StockoutEvidenceError(f"{field} debe ser una colección de fechas.")
    try:
        return {_day(value, field) for value in values}
    except TypeError:
        raise StockoutEvidenceError(f"{field} debe ser una colección de fechas.") from None


def _validate_event(
    event: Any,
    *,
    organization_id: int,
    branch_id: int,
    product_id: int,
) -> dict[str, Any]:
    if not isinstance(event, dict):
        raise StockoutEvidenceError("Cada evidencia debe ser un objeto.")
    if not isinstance(event.get("event_id"), str) or not event["event_id"].strip():
        raise StockoutEvidenceError("Cada evidencia requiere event_id.")
    if _positive_id(event.get("organization_id"), "organization_id") != organization_id:
        raise StockoutEvidenceError("La evidencia pertenece a otra organización.")
    if _positive_id(event.get("branch_id"), "branch_id") != branch_id:
        raise StockoutEvidenceError("La evidencia pertenece a otra sucursal.")
    if _positive_id(event.get("product_id"), "product_id") != product_id:
        raise StockoutEvidenceError("La evidencia pertenece a otro producto.")
    if event.get("approval_status") != "approved":
        raise StockoutEvidenceError("Solo se admite evidencia aprobada.")
    submitter = event.get("submitted_by")
    reviewer = event.get("reviewed_by")
    if not isinstance(submitter, str) or not submitter.strip():
        raise StockoutEvidenceError("Falta la identidad del remitente.")
    if not isinstance(reviewer, str) or not reviewer.strip() or submitter == reviewer:
        raise StockoutEvidenceError("La revisión debe realizarla una persona distinta del remitente.")
    if not isinstance(event.get("source_category"), str) or not event["source_category"].strip():
        raise StockoutEvidenceError("La evidencia debe identificar la categoría de fuente.")
    if not isinstance(event.get("source_reference"), str) or not event["source_reference"].strip():
        raise StockoutEvidenceError("La evidencia debe identificar su referencia de fuente.")
    digest = event.get("content_sha256")
    if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
        raise StockoutEvidenceError("content_sha256 debe ser un SHA-256 hexadecimal.")
    kind = event.get("observation_kind")
    status = event.get("status")
    if kind not in {"interval", "point"}:
        raise StockoutEvidenceError("observation_kind debe ser interval o point.")
    if status not in _INTERVAL_STATUSES:
        raise StockoutEvidenceError("La evidencia contiene un estado desconocido.")

    normalized = dict(event)
    normalized["event_id"] = event["event_id"].strip()
    normalized["status"] = status
    if kind == "interval":
        start = _timestamp(event.get("starts_at"), "starts_at")
        end = _timestamp(event.get("ends_at"), "ends_at")
        if end <= start:
            raise StockoutEvidenceError("El intervalo debe terminar después de comenzar.")
        normalized["starts_at"] = start
        normalized["ends_at"] = end
    else:
        normalized["observed_at"] = _timestamp(event.get("observed_at"), "observed_at")
    return normalized


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, tzinfo=PANAMA_TZ)
    return start, start + timedelta(days=1)


def classify_stockout_evidence(
    events: list[dict[str, Any]],
    *,
    organization_id: int,
    branch_id: int,
    product_id: int,
    calendar_dates: Iterable[Any],
    assortment_dates: Iterable[Any],
) -> dict[str, Any]:
    """Classify daily availability without inferring duration from point samples.

    A confirmed stockout interval censors every operating day it intersects.
    Point observations and possible-stockout intervals produce only a
    possible_stockout day. A day is confirmed available only when approved
    confirmed-availability intervals continuously cover its entire local day.
    Unknown days remain unknown. No result from this function enables forecasts.
    """
    organization = _positive_id(organization_id, "organization_id")
    branch = _positive_id(branch_id, "branch_id")
    product = _positive_id(product_id, "product_id")
    if not isinstance(events, list):
        raise StockoutEvidenceError("events debe ser una lista.")
    calendar = _date_collection(calendar_dates, "calendar_dates")
    assortment = _date_collection(assortment_dates, "assortment_dates")
    if not calendar:
        raise StockoutEvidenceError("calendar_dates no puede estar vacío.")
    if not assortment.issubset(calendar):
        raise StockoutEvidenceError("assortment_dates debe estar contenido en calendar_dates.")

    normalized_events = []
    seen_ids = set()
    for raw in events:
        item = _validate_event(
            raw,
            organization_id=organization,
            branch_id=branch,
            product_id=product,
        )
        if item["event_id"] in seen_ids:
            raise StockoutEvidenceError("Hay event_id duplicados.")
        seen_ids.add(item["event_id"])
        normalized_events.append(item)

    daily = []
    counts = {
        "confirmed_stockout": 0,
        "possible_stockout": 0,
        "confirmed_available": 0,
        "unknown": 0,
        "not_assorted": 0,
    }
    for day in sorted(calendar):
        if day not in assortment:
            status = "not_assorted"
        else:
            day_start, day_end = _day_bounds(day)
            confirmed_stockout = False
            possible_signal = False
            available_intervals: list[tuple[datetime, datetime]] = []

            for event in normalized_events:
                kind = event["observation_kind"]
                state = event["status"]
                if kind == "point":
                    observed = event["observed_at"]
                    if day_start <= observed < day_end and state in {
                        "confirmed_stockout", "possible_stockout"
                    }:
                        # A point proves only the observed instant, not duration.
                        possible_signal = True
                    continue

                start, end = event["starts_at"], event["ends_at"]
                intersects = start < day_end and end > day_start
                if not intersects:
                    continue
                if state == "confirmed_stockout":
                    confirmed_stockout = True
                elif state == "possible_stockout":
                    possible_signal = True
                elif state == "confirmed_available":
                    available_intervals.append((max(start, day_start), min(end, day_end)))

            if confirmed_stockout:
                status = "confirmed_stockout"
            elif possible_signal:
                status = "possible_stockout"
            else:
                # Merge overlapping/adjacent intervals and require full-day coverage.
                available_intervals.sort()
                cursor = day_start
                for start, end in available_intervals:
                    if start > cursor:
                        break
                    if end > cursor:
                        cursor = end
                    if cursor >= day_end:
                        break
                status = "confirmed_available" if cursor >= day_end else "unknown"

        counts[status] += 1
        daily.append({"business_date": day.isoformat(), "status": status})

    has_unknown = counts["unknown"] > 0
    has_stockout = counts["confirmed_stockout"] > 0 or counts["possible_stockout"] > 0
    return {
        "status": "incomplete_availability_evidence" if has_unknown or has_stockout else "availability_classified",
        "forecast_eligible": False,
        "scope": {
            "organization_id": organization,
            "branch_id": branch,
            "product_id": product,
            "timezone": "America/Panama",
            "interval_semantics": "[start, end)",
        },
        "counts": counts,
        "daily": daily,
        "confirmed_stockout_dates": [
            item["business_date"] for item in daily if item["status"] == "confirmed_stockout"
        ],
        "possible_stockout_dates": [
            item["business_date"] for item in daily if item["status"] == "possible_stockout"
        ],
        "unknown_dates": [
            item["business_date"] for item in daily if item["status"] == "unknown"
        ],
        "warnings": [
            "Un punto de observación no demuestra la duración de un quiebre ni la disponibilidad del día completo.",
            "Una fecha desconocida nunca se interpreta como disponibilidad confirmada.",
            "Un intervalo confirmado de quiebre censura el día operativo que intersecta.",
            "La clasificación no autentica por sí sola el sistema externo que originó la evidencia.",
            "Este contrato no habilita ni ejecuta pronósticos.",
        ],
    }
