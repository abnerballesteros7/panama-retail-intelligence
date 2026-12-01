"""Strict CSV contracts for branch calendar and product assortment evidence.

This module is intentionally pure Python: it validates evidence files but does
not authenticate actors, establish source trust, write to a database, or grant
forecast eligibility by itself.
"""
from __future__ import annotations

import csv
from datetime import date, datetime, timedelta
from io import StringIO
from typing import Any, Iterable


MAX_EVIDENCE_CSV_BYTES = 5 * 1024 * 1024
MAX_EVIDENCE_PERIOD_DAYS = 36_525
CALENDAR_COLUMNS = ("business_date", "day_status", "source_reference")
ASSORTMENT_COLUMNS = (
    "sku", "status", "effective_from", "effective_to", "source_reference"
)
CALENDAR_STATUSES = frozenset({"expected_reporting_day", "confirmed_closed"})
ASSORTMENT_STATUSES = frozenset({"assorted", "not_assorted"})


class EvidenceCSVError(ValueError):
    """Raised when an operational evidence CSV is malformed or incomplete."""


def _period_date(value: Any, field: str) -> date:
    if isinstance(value, datetime):
        raise EvidenceCSVError(f"{field} debe ser una fecha sin hora.")
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise EvidenceCSVError(f"{field} debe usar el formato YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise EvidenceCSVError(f"{field} debe usar el formato YYYY-MM-DD.") from None
    if parsed.isoformat() != value:
        raise EvidenceCSVError(f"{field} debe usar el formato YYYY-MM-DD.")
    return parsed


def _csv_text(content: str | bytes) -> str:
    if isinstance(content, bytes):
        if len(content) > MAX_EVIDENCE_CSV_BYTES:
            raise EvidenceCSVError("El archivo supera el límite de 5 MB.")
        try:
            return content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise EvidenceCSVError("El archivo debe estar codificado en UTF-8.") from None
    if not isinstance(content, str):
        raise EvidenceCSVError("El contenido CSV debe ser texto o bytes.")
    if len(content.encode("utf-8")) > MAX_EVIDENCE_CSV_BYTES:
        raise EvidenceCSVError("El archivo supera el límite de 5 MB.")
    return content.lstrip("\ufeff")


def _read_rows(content: str | bytes, expected_columns: tuple[str, ...]) -> list[tuple[int, dict[str, str]]]:
    text = _csv_text(content)
    if not text.strip():
        raise EvidenceCSVError("El archivo CSV está vacío.")
    try:
        reader = csv.DictReader(StringIO(text, newline=""), strict=True)
        headers = reader.fieldnames
        if headers is None:
            raise EvidenceCSVError("El archivo CSV no contiene encabezados.")
        if len(headers) != len(set(headers)):
            raise EvidenceCSVError("El archivo contiene encabezados duplicados.")
        if tuple(headers) != expected_columns:
            raise EvidenceCSVError(
                "Encabezados inválidos. Se esperan exactamente: "
                + ", ".join(expected_columns)
                + "."
            )
        rows: list[tuple[int, dict[str, str]]] = []
        for line_number, row in enumerate(reader, start=2):
            if None in row:
                raise EvidenceCSVError(f"La fila {line_number} contiene columnas adicionales.")
            values = {key: (value or "").strip() for key, value in row.items()}
            if not any(values.values()):
                continue
            if any(not value for value in values.values()):
                raise EvidenceCSVError(f"La fila {line_number} contiene campos vacíos.")
            rows.append((line_number, values))
    except csv.Error as error:
        raise EvidenceCSVError(f"CSV mal formado: {error}.") from None
    if not rows:
        raise EvidenceCSVError("El archivo no contiene registros.")
    return rows


def _days_inclusive(start: date, end: date) -> list[date]:
    count = (end - start).days + 1
    return [start + timedelta(days=offset) for offset in range(count)]


def calendar_csv_template() -> str:
    """Return a UTF-8 CSV template header; every date needs an explicit row."""
    return ",".join(CALENDAR_COLUMNS) + "\n"


def assortment_csv_template() -> str:
    """Return a UTF-8 CSV template header for effective-dated SKU states."""
    return ",".join(ASSORTMENT_COLUMNS) + "\n"


def validate_calendar_evidence_csv(
    content: str | bytes, *, period_start: Any, period_end: Any
) -> dict[str, Any]:
    """Validate a complete daily calendar, including explicit closed dates.

    A row is required for every calendar date in the requested interval.
    The caller must separately bind this result to an authenticated branch,
    source identity, review decision, and immutable evidence version.
    """
    start = _period_date(period_start, "period_start")
    end = _period_date(period_end, "period_end")
    if start > end:
        raise EvidenceCSVError("period_start no puede ser posterior a period_end.")
    if (end - start).days + 1 > MAX_EVIDENCE_PERIOD_DAYS:
        raise EvidenceCSVError("El período supera el máximo permitido de 100 años.")

    rows = _read_rows(content, CALENDAR_COLUMNS)
    by_day: dict[date, dict[str, str]] = {}
    for line_number, values in rows:
        day = _period_date(values["business_date"], f"business_date (fila {line_number})")
        if day < start or day > end:
            raise EvidenceCSVError(f"La fecha de la fila {line_number} está fuera del período.")
        if day in by_day:
            raise EvidenceCSVError(f"Fecha duplicada en la fila {line_number}: {day.isoformat()}.")
        status = values["day_status"]
        if status not in CALENDAR_STATUSES:
            raise EvidenceCSVError(
                f"Estado inválido en la fila {line_number}; use "
                "expected_reporting_day o confirmed_closed."
            )
        by_day[day] = {
            "date": day.isoformat(),
            "status": status,
            "source_reference": values["source_reference"],
            "source_row_number": line_number,
        }

    expected = _days_inclusive(start, end)
    missing = [day.isoformat() for day in expected if day not in by_day]
    if missing:
        preview = ", ".join(missing[:10])
        suffix = "…" if len(missing) > 10 else ""
        raise EvidenceCSVError(
            f"Calendario incompleto: faltan {len(missing)} fechas ({preview}{suffix})."
        )

    normalized = [by_day[day] for day in expected]
    return {
        "status": "validated",
        "period": {"start_date": start.isoformat(), "end_date": end.isoformat()},
        "complete": True,
        "days": normalized,
        "counts": {
            "expected_reporting_day": sum(
                row["status"] == "expected_reporting_day" for row in normalized
            ),
            "confirmed_closed": sum(
                row["status"] == "confirmed_closed" for row in normalized
            ),
        },
        "trust": "unverified_pending_authorized_review",
    }


def _normalize_expected_skus(expected_skus: Iterable[str]) -> dict[str, str]:
    if isinstance(expected_skus, (str, bytes)):
        raise EvidenceCSVError("expected_skus debe ser una colección de SKU.")
    try:
        values = list(expected_skus)
    except TypeError:
        raise EvidenceCSVError("expected_skus debe ser una colección de SKU.") from None
    if not values:
        raise EvidenceCSVError("Debe proporcionar el catálogo autorizado de SKU de la sucursal.")
    normalized: dict[str, str] = {}
    for sku in values:
        if not isinstance(sku, str) or not sku.strip():
            raise EvidenceCSVError("El catálogo contiene un SKU vacío o inválido.")
        clean = sku.strip()
        key = clean.casefold()
        if key in normalized:
            raise EvidenceCSVError("El catálogo contiene SKU duplicados sin distinguir mayúsculas.")
        normalized[key] = clean
    return normalized


def validate_assortment_evidence_csv(
    content: str | bytes,
    *,
    coverage_start: Any,
    coverage_end: Any,
    expected_skus: Iterable[str],
) -> dict[str, Any]:
    """Validate continuous, non-overlapping assortment states for each SKU.

    Each authorized SKU must have adjacent inclusive intervals spanning the
    entire declared coverage. Both assorted and not_assorted must be explicit.
    SKU membership must come from the authenticated branch catalog, not the
    uploaded file. This validator does not independently verify source truth.
    """
    start = _period_date(coverage_start, "coverage_start")
    end = _period_date(coverage_end, "coverage_end")
    if start > end:
        raise EvidenceCSVError("coverage_start no puede ser posterior a coverage_end.")
    if (end - start).days + 1 > MAX_EVIDENCE_PERIOD_DAYS:
        raise EvidenceCSVError("La cobertura supera el máximo permitido de 100 años.")
    authorized = _normalize_expected_skus(expected_skus)
    rows = _read_rows(content, ASSORTMENT_COLUMNS)

    intervals: dict[str, list[dict[str, Any]]] = {key: [] for key in authorized}
    for line_number, values in rows:
        sku_key = values["sku"].casefold()
        if sku_key not in authorized:
            raise EvidenceCSVError(
                f"SKU no autorizado o inexistente en la sucursal en la fila {line_number}: "
                f"{values['sku']}."
            )
        status = values["status"]
        if status not in ASSORTMENT_STATUSES:
            raise EvidenceCSVError(
                f"Estado inválido en la fila {line_number}; use assorted o not_assorted."
            )
        interval_start = _period_date(
            values["effective_from"], f"effective_from (fila {line_number})"
        )
        interval_end = _period_date(
            values["effective_to"], f"effective_to (fila {line_number})"
        )
        if interval_start > interval_end:
            raise EvidenceCSVError(f"Rango invertido en la fila {line_number}.")
        if interval_start < start or interval_end > end:
            raise EvidenceCSVError(f"El período de la fila {line_number} excede la cobertura.")
        intervals[sku_key].append({
            "sku": authorized[sku_key],
            "status": status,
            "effective_from": interval_start,
            "effective_to": interval_end,
            "source_reference": values["source_reference"],
            "source_row": line_number,
        })

    normalized: list[dict[str, str]] = []
    for sku_key, sku in authorized.items():
        sku_intervals = sorted(
            intervals[sku_key], key=lambda item: (item["effective_from"], item["effective_to"])
        )
        if not sku_intervals:
            raise EvidenceCSVError(f"Falta el historial de surtido del SKU {sku}.")
        expected_next = start
        for interval in sku_intervals:
            interval_start = interval["effective_from"]
            interval_end = interval["effective_to"]
            if interval_start < expected_next:
                raise EvidenceCSVError(
                    f"Hay períodos solapados o duplicados para el SKU {sku} "
                    f"(fila {interval['source_row']})."
                )
            if interval_start > expected_next:
                raise EvidenceCSVError(
                    f"Hay un vacío en el historial del SKU {sku} desde "
                    f"{expected_next.isoformat()} hasta "
                    f"{(interval_start - timedelta(days=1)).isoformat()}."
                )
            normalized.append({
                "sku": sku,
                "status": interval["status"],
                "effective_from": interval_start.isoformat(),
                "effective_to": interval_end.isoformat(),
                "source_reference": interval["source_reference"],
            })
            expected_next = interval_end + timedelta(days=1)
        if expected_next != end + timedelta(days=1):
            raise EvidenceCSVError(
                f"El historial del SKU {sku} no cubre hasta {end.isoformat()}."
            )

    counts = {
        "assorted_days": sum(
            (date.fromisoformat(row["effective_to"]) - date.fromisoformat(row["effective_from"])).days + 1
            for row in normalized if row["status"] == "assorted"
        ),
        "not_assorted_days": sum(
            (date.fromisoformat(row["effective_to"]) - date.fromisoformat(row["effective_from"])).days + 1
            for row in normalized if row["status"] == "not_assorted"
        ),
    }
    return {
        "status": "validated",
        "coverage": {"start_date": start.isoformat(), "end_date": end.isoformat()},
        "complete": True,
        "sku_count": len(authorized),
        "intervals": normalized,
        "counts": counts,
        "trust": "unverified_pending_authorized_review",
    }
