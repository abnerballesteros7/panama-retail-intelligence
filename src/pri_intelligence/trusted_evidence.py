"""Load only database-approved operational evidence into a trusted contract.

This adapter reads through the authenticated Supabase client and therefore
remains subject to PostgreSQL RLS. It does not execute forecasts, register an
AI capability, or claim that a reviewed source is externally authenticated.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
import re
from typing import Any

from src.db_pagination import fetch_all_pages
from src.pri_ai_core.security import has_permission
from src.pri_intelligence.calendar import (
    CalendarEvidenceError,
    build_calendar_assortment_contract,
)


SUBMISSION_CONTRACT_VERSION = "pri-evidence-submission-v1"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_ALLOWED_CALENDAR_STATUS = {"expected_reporting_day", "confirmed_closed"}
_ALLOWED_ASSORTMENT_STATUS = {"assorted", "not_assorted"}


class TrustedOperationalEvidenceError(ValueError):
    """Raised when approved operational evidence is missing or contradictory."""


def _parse_day(value: Any, field: str) -> date:
    if isinstance(value, datetime):
        raise TrustedOperationalEvidenceError(f"{field} debe ser una fecha sin hora.")
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise TrustedOperationalEvidenceError(f"{field} debe usar YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise TrustedOperationalEvidenceError(f"{field} debe usar YYYY-MM-DD.") from None
    if parsed.isoformat() != value:
        raise TrustedOperationalEvidenceError(f"{field} debe usar YYYY-MM-DD.")
    return parsed


def _positive_id(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise TrustedOperationalEvidenceError(f"{field} debe ser un identificador positivo.")
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        raise TrustedOperationalEvidenceError(f"{field} debe ser un identificador positivo.") from None
    if parsed <= 0 or str(parsed) != str(value):
        raise TrustedOperationalEvidenceError(f"{field} debe ser un identificador positivo.")
    return parsed


def _unavailable(reason: str) -> dict[str, Any]:
    return {
        "status": "incomplete_evidence",
        "operational_evidence_ready": False,
        "forecast_eligible": False,
        "evidence_classification": "database_approved_immutable",
        "reason": reason,
        "warnings": [
            "No se habilita ningún pronóstico cuando falta evidencia aprobada o su integridad no puede verificarse."
        ],
    }


def _validate_approved_batch(
    batch: dict[str, Any],
    *,
    branch_id: int,
    evidence_kind: str,
    start: date,
    end: date,
    approval_events: list[dict[str, Any]],
) -> None:
    if not isinstance(batch, dict):
        raise TrustedOperationalEvidenceError("El lote de evidencia no es válido.")
    if batch.get("status") != "approved":
        raise TrustedOperationalEvidenceError("El lote no está aprobado.")
    if batch.get("evidence_kind") != evidence_kind:
        raise TrustedOperationalEvidenceError("El tipo de evidencia no coincide.")
    if _positive_id(batch.get("supermarket_id"), "supermarket_id") != branch_id:
        raise TrustedOperationalEvidenceError("El lote pertenece a otra sucursal.")
    if batch.get("validation_status") != "passed":
        raise TrustedOperationalEvidenceError("La validación estructural no está aprobada.")
    if batch.get("validator_version") != SUBMISSION_CONTRACT_VERSION:
        raise TrustedOperationalEvidenceError("La versión del contrato de envío no está soportada.")
    digest = batch.get("content_sha256")
    if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
        raise TrustedOperationalEvidenceError("El resumen SHA-256 del lote no es válido.")
    if not isinstance(batch.get("source_category"), str) or not batch["source_category"].strip():
        raise TrustedOperationalEvidenceError("El lote no identifica una categoría de fuente.")
    if not batch.get("submitted_by") or not batch.get("reviewed_by"):
        raise TrustedOperationalEvidenceError("Falta la identidad del remitente o revisor.")
    if str(batch["submitted_by"]) == str(batch["reviewed_by"]):
        raise TrustedOperationalEvidenceError("El remitente no puede aprobar su propio lote.")
    if not batch.get("reviewed_at") or not isinstance(batch.get("review_reason"), str) or not batch["review_reason"].strip():
        raise TrustedOperationalEvidenceError("La aprobación no tiene fecha o motivo registrado.")

    coverage_start = _parse_day(batch.get("coverage_start"), "coverage_start")
    coverage_end = _parse_day(batch.get("coverage_end"), "coverage_end")
    if coverage_start > start or coverage_end < end:
        raise TrustedOperationalEvidenceError("El lote no cubre todo el período solicitado.")

    matching_events = [
        event for event in approval_events
        if isinstance(event, dict)
        and event.get("event_type") == "approved"
        and str(event.get("actor_id")) == str(batch.get("reviewed_by"))
        and event.get("batch_sha256") == digest
        and isinstance(event.get("reason"), str)
        and event["reason"].strip()
    ]
    if not matching_events:
        raise TrustedOperationalEvidenceError(
            "No existe un evento de aprobación que coincida con el lote y su revisor."
        )


def _validate_calendar_rows(
    rows: list[dict[str, Any]],
    *,
    start: date,
    end: date,
) -> tuple[list[str], list[str]]:
    expected_days = [
        start + timedelta(days=offset)
        for offset in range((end - start).days + 1)
    ]
    by_day: dict[date, str] = {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise TrustedOperationalEvidenceError(f"La fila de calendario {index + 1} no es válida.")
        day = _parse_day(row.get("business_date"), f"calendar_rows[{index}].business_date")
        status = row.get("operating_status")
        if status not in _ALLOWED_CALENDAR_STATUS:
            raise TrustedOperationalEvidenceError("El calendario contiene un estado desconocido.")
        if not isinstance(row.get("source_reference"), str) or not row["source_reference"].strip():
            raise TrustedOperationalEvidenceError("Una fecha del calendario no identifica su fuente.")
        if day in by_day:
            raise TrustedOperationalEvidenceError("El calendario contiene fechas duplicadas.")
        if day < start or day > end:
            continue
        by_day[day] = status

    if set(by_day) != set(expected_days):
        raise TrustedOperationalEvidenceError(
            "El calendario aprobado no contiene exactamente todas las fechas solicitadas."
        )
    operating = [day.isoformat() for day in expected_days if by_day[day] == "expected_reporting_day"]
    closed = [day.isoformat() for day in expected_days if by_day[day] == "confirmed_closed"]
    if not operating:
        raise TrustedOperationalEvidenceError("El período no contiene días esperados de operación.")
    return operating, closed


def _validate_assortment_rows(
    rows: list[dict[str, Any]],
    *,
    branch_product_id: int,
    start: date,
    end: date,
) -> list[dict[str, str]]:
    intervals: list[tuple[date, date, str]] = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise TrustedOperationalEvidenceError(f"El intervalo de surtido {index + 1} no es válido.")
        if _positive_id(row.get("product_id"), "product_id") != branch_product_id:
            continue
        status = row.get("assortment_status")
        if status not in _ALLOWED_ASSORTMENT_STATUS:
            raise TrustedOperationalEvidenceError("El historial de surtido contiene un estado desconocido.")
        if not isinstance(row.get("source_reference"), str) or not row["source_reference"].strip():
            raise TrustedOperationalEvidenceError("Un intervalo de surtido no identifica su fuente.")
        interval_start = _parse_day(row.get("effective_start"), f"assortment_rows[{index}].effective_start")
        interval_end = _parse_day(row.get("effective_end"), f"assortment_rows[{index}].effective_end")
        if interval_end < interval_start:
            raise TrustedOperationalEvidenceError("Un intervalo de surtido tiene fechas invertidas.")
        clipped_start = max(start, interval_start)
        clipped_end = min(end, interval_end)
        if clipped_start <= clipped_end:
            intervals.append((clipped_start, clipped_end, status))

    intervals.sort(key=lambda item: (item[0], item[1]))
    cursor = start
    active_periods: list[dict[str, str]] = []
    for interval_start, interval_end, status in intervals:
        if interval_start < cursor:
            raise TrustedOperationalEvidenceError("Los intervalos de surtido se solapan.")
        if interval_start > cursor:
            raise TrustedOperationalEvidenceError("El historial de surtido contiene días desconocidos.")
        if status == "assorted":
            active_periods.append({
                "start_date": interval_start.isoformat(),
                "end_date": interval_end.isoformat(),
            })
        cursor = interval_end + timedelta(days=1)

    if cursor != end + timedelta(days=1):
        raise TrustedOperationalEvidenceError("El historial de surtido no cubre todo el período solicitado.")
    return active_periods


def build_approved_operational_evidence_contract(
    *,
    branch_id: Any,
    product_id: Any,
    start_date: Any,
    end_date: Any,
    calendar_batch: dict[str, Any],
    calendar_rows: list[dict[str, Any]],
    calendar_approval_events: list[dict[str, Any]],
    assortment_batch: dict[str, Any],
    assortment_rows: list[dict[str, Any]],
    assortment_approval_events: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build an evidence contract only from matching approved immutable batches."""
    branch = _positive_id(branch_id, "branch_id")
    product = _positive_id(product_id, "product_id")
    start = _parse_day(start_date, "start_date")
    end = _parse_day(end_date, "end_date")
    if start > end:
        raise TrustedOperationalEvidenceError("start_date no puede ser posterior a end_date.")

    _validate_approved_batch(
        calendar_batch,
        branch_id=branch,
        evidence_kind="branch_calendar",
        start=start,
        end=end,
        approval_events=calendar_approval_events,
    )
    _validate_approved_batch(
        assortment_batch,
        branch_id=branch,
        evidence_kind="product_assortment",
        start=start,
        end=end,
        approval_events=assortment_approval_events,
    )
    if calendar_batch.get("organization_id") != assortment_batch.get("organization_id"):
        raise TrustedOperationalEvidenceError("La evidencia pertenece a organizaciones distintas.")

    operating_dates, closed_dates = _validate_calendar_rows(
        calendar_rows, start=start, end=end
    )
    active_periods = _validate_assortment_rows(
        assortment_rows,
        branch_product_id=product,
        start=start,
        end=end,
    )

    try:
        contract = build_calendar_assortment_contract(
            start_date=start,
            end_date=end,
            operating_dates=operating_dates,
            calendar_source=f"approved_batch:{calendar_batch['id']}",
            calendar_complete=True,
            assortment_coverage_start=start,
            assortment_coverage_end=end,
            active_periods=active_periods,
            assortment_source=f"approved_batch:{assortment_batch['id']}",
            assortment_complete=True,
        )
    except CalendarEvidenceError as error:
        raise TrustedOperationalEvidenceError(str(error)) from None

    contract["evidence_classification"] = "database_approved_immutable"
    contract["operational_evidence_ready"] = True
    # Sales coverage, inventory availability, and forecast backtesting are separate gates.
    contract["forecast_eligible"] = False
    contract["forecast_block_reason"] = "sales_coverage_not_evaluated"
    contract["calendar"]["closed_dates"] = closed_dates
    contract["provenance"] = {
        "calendar": _batch_provenance(calendar_batch),
        "assortment": _batch_provenance(assortment_batch),
        "branch_id": branch,
        "product_id": product,
    }
    contract["warnings"] = list(contract.get("warnings", [])) + [
        "La evidencia está aprobada y su historial de revisión coincide con el lote, pero la fuente externa no ha sido autenticada.",
        "La elegibilidad del pronóstico permanece desactivada hasta evaluar ventas, inventario y cobertura histórica.",
    ]
    return contract


def _batch_provenance(batch: dict[str, Any]) -> dict[str, Any]:
    return {
        "batch_id": batch.get("id"),
        "evidence_kind": batch.get("evidence_kind"),
        "source_category": batch.get("source_category"),
        "source_reference": batch.get("source_reference"),
        "original_filename": batch.get("original_filename"),
        "content_sha256": batch.get("content_sha256"),
        "byte_size": batch.get("byte_size"),
        "coverage_start": batch.get("coverage_start"),
        "coverage_end": batch.get("coverage_end"),
        "validator_version": batch.get("validator_version"),
        "submitted_by": batch.get("submitted_by"),
        "submitted_at": batch.get("submitted_at"),
        "reviewed_by": batch.get("reviewed_by"),
        "reviewed_at": batch.get("reviewed_at"),
        "review_reason": batch.get("review_reason"),
        "supersedes_batch_id": batch.get("supersedes_batch_id"),
    }


def _approved_batches_for_period(
    supabase,
    *,
    branch_id: int,
    evidence_kind: str,
    start: date,
    end: date,
) -> list[dict[str, Any]]:
    query = (
        supabase.table("operational_evidence_batches")
        .select(
            "id, organization_id, supermarket_id, evidence_kind, source_category, "
            "source_reference, original_filename, content_sha256, byte_size, "
            "coverage_start, coverage_end, validator_version, validation_status, "
            "status, submitted_by, submitted_at, reviewed_by, reviewed_at, "
            "review_reason, supersedes_batch_id"
        )
        .eq("supermarket_id", branch_id)
        .eq("evidence_kind", evidence_kind)
        .eq("status", "approved")
        .lte("coverage_start", start.isoformat())
        .gte("coverage_end", end.isoformat())
        .order("submitted_at", desc=True)
    )
    return fetch_all_pages(query, page_size=1000)


def _approval_events_for_batch(supabase, batch_id: int) -> list[dict[str, Any]]:
    query = (
        supabase.table("operational_evidence_review_events")
        .select("event_type, actor_id, occurred_at, reason, batch_sha256")
        .eq("batch_id", batch_id)
        .eq("event_type", "approved")
        .order("occurred_at")
    )
    return fetch_all_pages(query, page_size=1000)


def load_approved_operational_evidence_contract(
    supabase,
    principal: dict[str, Any],
    *,
    branch_id: Any,
    product_id: Any,
    start_date: Any,
    end_date: Any,
) -> dict[str, Any]:
    """Read approved calendar and assortment evidence under authenticated RLS."""
    try:
        branch = _positive_id(branch_id, "branch_id")
        product = _positive_id(product_id, "product_id")
        start = _parse_day(start_date, "start_date")
        end = _parse_day(end_date, "end_date")
        if start > end:
            raise TrustedOperationalEvidenceError("start_date no puede ser posterior a end_date.")
        if not has_permission(principal, "operational_evidence.read", branch_id=branch):
            raise TrustedOperationalEvidenceError("El usuario no tiene permiso de lectura de evidencia en esta sucursal.")

        calendar_batches = _approved_batches_for_period(
            supabase,
            branch_id=branch,
            evidence_kind="branch_calendar",
            start=start,
            end=end,
        )
        assortment_batches = _approved_batches_for_period(
            supabase,
            branch_id=branch,
            evidence_kind="product_assortment",
            start=start,
            end=end,
        )
        if len(calendar_batches) != 1 or len(assortment_batches) != 1:
            raise TrustedOperationalEvidenceError(
                "Se requiere exactamente un lote aprobado y no ambiguo para calendario y surtido."
            )

        calendar_batch = calendar_batches[0]
        assortment_batch = assortment_batches[0]
        calendar_rows = fetch_all_pages(
            supabase.table("branch_operating_calendar_evidence")
            .select("business_date, operating_status, source_reference, source_row_number")
            .eq("batch_id", calendar_batch["id"])
            .order("business_date"),
            page_size=1000,
        )
        assortment_rows = fetch_all_pages(
            supabase.table("branch_product_assortment_evidence")
            .select(
                "product_id, assortment_status, effective_start, effective_end, "
                "source_reference, source_row_number"
            )
            .eq("batch_id", assortment_batch["id"])
            .eq("product_id", product)
            .order("effective_start"),
            page_size=1000,
        )
        calendar_events = _approval_events_for_batch(supabase, int(calendar_batch["id"]))
        assortment_events = _approval_events_for_batch(supabase, int(assortment_batch["id"]))

        return build_approved_operational_evidence_contract(
            branch_id=branch,
            product_id=product,
            start_date=start,
            end_date=end,
            calendar_batch=calendar_batch,
            calendar_rows=calendar_rows,
            calendar_approval_events=calendar_events,
            assortment_batch=assortment_batch,
            assortment_rows=assortment_rows,
            assortment_approval_events=assortment_events,
        )
    except TrustedOperationalEvidenceError as error:
        return _unavailable(str(error))
    except Exception:
        # Fail closed: do not surface backend details or accept unverified fallbacks.
        return _unavailable("No se pudo verificar la evidencia aprobada bajo los permisos actuales.")
