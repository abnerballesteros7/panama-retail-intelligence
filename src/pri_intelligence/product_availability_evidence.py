"""Load approved, tenant-scoped product availability evidence under RLS.

This adapter normalizes immutable database evidence for the pure-Python
stockout classifier. It never enables forecasting or authenticates the
external POS/ERP source represented by a reviewed batch.
"""
from __future__ import annotations

from datetime import date, datetime
import re
from typing import Any

from src.db_pagination import fetch_all_pages
from src.pri_ai_core.security import has_permission
from src.pri_intelligence.stockout_evidence import (
    StockoutEvidenceError,
    classify_stockout_evidence,
)

SUBMISSION_CONTRACT_VERSION = "pri-availability-submission-v1"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class ProductAvailabilityEvidenceError(ValueError):
    """Raised when approved product availability evidence is invalid."""


def _positive_id(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise ProductAvailabilityEvidenceError(f"{field} debe ser un entero positivo.")
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        raise ProductAvailabilityEvidenceError(f"{field} debe ser un entero positivo.") from None
    if parsed <= 0 or str(parsed) != str(value):
        raise ProductAvailabilityEvidenceError(f"{field} debe ser un entero positivo.")
    return parsed


def _day(value: Any, field: str) -> date:
    if isinstance(value, datetime):
        raise ProductAvailabilityEvidenceError(f"{field} debe ser una fecha sin hora.")
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise ProductAvailabilityEvidenceError(f"{field} debe usar YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ProductAvailabilityEvidenceError(f"{field} debe usar YYYY-MM-DD.") from None
    if parsed.isoformat() != value:
        raise ProductAvailabilityEvidenceError(f"{field} debe usar YYYY-MM-DD.")
    return parsed


def _unavailable(reason: str) -> dict[str, Any]:
    return {
        "status": "incomplete_availability_evidence",
        "availability_evidence_ready": False,
        "forecast_eligible": False,
        "evidence_classification": "database_approved_immutable",
        "reason": reason,
        "classification": None,
        "provenance": None,
        "warnings": [
            "No se habilita ningún pronóstico cuando falta evidencia de disponibilidad aprobada o su integridad no puede verificarse.",
            "La aprobación y el SHA-256 no autentican por sí solos el sistema externo que originó los datos.",
        ],
    }


def _validate_batch(
    batch: dict[str, Any],
    *,
    branch_id: int,
    start: date,
    end: date,
    approval_events: list[dict[str, Any]],
) -> None:
    if not isinstance(batch, dict):
        raise ProductAvailabilityEvidenceError("El lote de disponibilidad no es válido.")
    if batch.get("status") != "approved":
        raise ProductAvailabilityEvidenceError("El lote de disponibilidad no está aprobado.")
    if batch.get("evidence_kind") != "product_availability":
        raise ProductAvailabilityEvidenceError("El tipo de lote no es product_availability.")
    if _positive_id(batch.get("supermarket_id"), "supermarket_id") != branch_id:
        raise ProductAvailabilityEvidenceError("El lote pertenece a otra sucursal.")
    if batch.get("validation_status") != "passed":
        raise ProductAvailabilityEvidenceError("La validación estructural del lote no está aprobada.")
    if batch.get("validator_version") != SUBMISSION_CONTRACT_VERSION:
        raise ProductAvailabilityEvidenceError("La versión del contrato de envío no está soportada.")
    digest = batch.get("content_sha256")
    if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
        raise ProductAvailabilityEvidenceError("El SHA-256 del lote no es válido.")
    if not isinstance(batch.get("source_category"), str) or not batch["source_category"].strip():
        raise ProductAvailabilityEvidenceError("El lote no identifica la categoría de fuente.")
    if not isinstance(batch.get("source_reference"), str) or not batch["source_reference"].strip():
        raise ProductAvailabilityEvidenceError("El lote no identifica la referencia de fuente.")
    submitter = batch.get("submitted_by")
    reviewer = batch.get("reviewed_by")
    if not submitter or not reviewer or str(submitter) == str(reviewer):
        raise ProductAvailabilityEvidenceError("La revisión debe realizarla una persona distinta del remitente.")
    if not batch.get("reviewed_at") or not isinstance(batch.get("review_reason"), str) or not batch["review_reason"].strip():
        raise ProductAvailabilityEvidenceError("La aprobación no tiene fecha o motivo registrado.")

    coverage_start = _day(batch.get("coverage_start"), "coverage_start")
    coverage_end = _day(batch.get("coverage_end"), "coverage_end")
    if coverage_start > start or coverage_end < end:
        raise ProductAvailabilityEvidenceError("El lote no cubre todo el período solicitado.")

    matching = [
        event for event in approval_events
        if isinstance(event, dict)
        and event.get("event_type") == "approved"
        and str(event.get("actor_id")) == str(reviewer)
        and event.get("batch_sha256") == digest
        and isinstance(event.get("reason"), str)
        and event["reason"].strip()
    ]
    if not matching:
        raise ProductAvailabilityEvidenceError(
            "No existe un evento de aprobación que coincida con el lote, el revisor y el digest."
        )


def _normalize_rows(
    rows: list[dict[str, Any]],
    *,
    batch: dict[str, Any],
    branch_id: int,
    product_id: int,
) -> list[dict[str, Any]]:
    if not isinstance(rows, list):
        raise ProductAvailabilityEvidenceError("Las filas de disponibilidad deben ser una lista.")
    normalized: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ProductAvailabilityEvidenceError(f"La fila {index + 1} no es válida.")
        row_id = _positive_id(row.get("id"), "id")
        if row_id in seen_ids:
            raise ProductAvailabilityEvidenceError("Hay identificadores de evidencia duplicados.")
        seen_ids.add(row_id)
        if _positive_id(row.get("batch_id"), "batch_id") != _positive_id(batch.get("id"), "batch_id"):
            raise ProductAvailabilityEvidenceError("Una fila pertenece a otro lote.")
        if _positive_id(row.get("supermarket_id"), "supermarket_id") != branch_id:
            raise ProductAvailabilityEvidenceError("Una fila pertenece a otra sucursal.")
        if _positive_id(row.get("organization_id"), "organization_id") != _positive_id(
            batch.get("organization_id"), "organization_id"
        ):
            raise ProductAvailabilityEvidenceError("Una fila pertenece a otra organización.")
        if _positive_id(row.get("product_id"), "product_id") != product_id:
            raise ProductAvailabilityEvidenceError("Una fila pertenece a otro producto.")
        source_reference = row.get("source_reference")
        if not isinstance(source_reference, str) or not source_reference.strip():
            raise ProductAvailabilityEvidenceError("Una fila no identifica su referencia de fuente.")
        observation_kind = row.get("observation_kind")
        availability_status = row.get("availability_status")
        if observation_kind not in {"point", "interval"}:
            raise ProductAvailabilityEvidenceError("La fila contiene un tipo de observación desconocido.")
        if availability_status not in {
            "confirmed_stockout", "possible_stockout", "confirmed_available"
        }:
            raise ProductAvailabilityEvidenceError("La fila contiene un estado de disponibilidad desconocido.")

        event = {
            "event_id": str(row_id),
            "organization_id": _positive_id(batch.get("organization_id"), "organization_id"),
            "branch_id": branch_id,
            "product_id": product_id,
            "approval_status": "approved",
            "submitted_by": str(batch["submitted_by"]),
            "reviewed_by": str(batch["reviewed_by"]),
            "source_category": batch["source_category"],
            "source_reference": source_reference.strip(),
            "content_sha256": batch["content_sha256"],
            "observation_kind": observation_kind,
            "status": availability_status,
        }
        if observation_kind == "point":
            event["observed_at"] = row.get("observed_at")
        else:
            event["starts_at"] = row.get("starts_at")
            event["ends_at"] = row.get("ends_at")
        normalized.append(event)
    return normalized


def build_approved_product_availability_contract(
    *,
    branch_id: Any,
    product_id: Any,
    start_date: Any,
    end_date: Any,
    calendar_dates: list[Any],
    assortment_dates: list[Any],
    batch: dict[str, Any],
    rows: list[dict[str, Any]],
    approval_events: list[dict[str, Any]],
) -> dict[str, Any]:
    """Classify availability only from one matching approved immutable batch."""
    branch = _positive_id(branch_id, "branch_id")
    product = _positive_id(product_id, "product_id")
    start = _day(start_date, "start_date")
    end = _day(end_date, "end_date")
    if start > end:
        raise ProductAvailabilityEvidenceError("start_date no puede ser posterior a end_date.")

    _validate_batch(
        batch,
        branch_id=branch,
        start=start,
        end=end,
        approval_events=approval_events,
    )
    normalized = _normalize_rows(
        rows, batch=batch, branch_id=branch, product_id=product
    )
    try:
        classification = classify_stockout_evidence(
            normalized,
            organization_id=_positive_id(batch.get("organization_id"), "organization_id"),
            branch_id=branch,
            product_id=product,
            calendar_dates=calendar_dates,
            assortment_dates=assortment_dates,
        )
    except StockoutEvidenceError as error:
        raise ProductAvailabilityEvidenceError(str(error)) from None

    return {
        "status": classification["status"],
        "availability_evidence_ready": classification["status"] == "availability_classified",
        "forecast_eligible": False,
        "evidence_classification": "database_approved_immutable",
        "classification": classification,
        "provenance": {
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
            "branch_id": branch,
            "product_id": product,
            "row_count": len(normalized),
        },
        "warnings": list(classification.get("warnings", [])) + [
            "La aprobación de la evidencia y su digest no autentican por sí solos el sistema POS/ERP externo.",
            "Esta integración clasifica disponibilidad histórica, pero no habilita pronósticos.",
        ],
    }


def load_approved_product_availability_contract(
    supabase,
    principal: dict[str, Any],
    *,
    branch_id: Any,
    product_id: Any,
    start_date: Any,
    end_date: Any,
    calendar_dates: list[Any],
    assortment_dates: list[Any],
) -> dict[str, Any]:
    """Load product availability through the authenticated Supabase client/RLS."""
    try:
        branch = _positive_id(branch_id, "branch_id")
        product = _positive_id(product_id, "product_id")
        start = _day(start_date, "start_date")
        end = _day(end_date, "end_date")
        if start > end:
            raise ProductAvailabilityEvidenceError("start_date no puede ser posterior a end_date.")
        if not has_permission(principal, "operational_evidence.read", branch_id=branch):
            raise ProductAvailabilityEvidenceError(
                "El usuario no tiene permiso de lectura de evidencia en esta sucursal."
            )

        batches = fetch_all_pages(
            supabase.table("operational_evidence_batches")
            .select(
                "id, organization_id, supermarket_id, evidence_kind, source_category, "
                "source_reference, original_filename, content_sha256, byte_size, "
                "coverage_start, coverage_end, validator_version, validation_status, "
                "status, submitted_by, submitted_at, reviewed_by, reviewed_at, review_reason"
            )
            .eq("supermarket_id", branch)
            .eq("evidence_kind", "product_availability")
            .eq("status", "approved")
            .lte("coverage_start", start.isoformat())
            .gte("coverage_end", end.isoformat())
            .order("submitted_at", desc=True),
            page_size=1000,
        )
        if len(batches) != 1:
            raise ProductAvailabilityEvidenceError(
                "Se requiere exactamente un lote aprobado y no ambiguo de disponibilidad para el período."
            )
        batch = batches[0]
        rows = fetch_all_pages(
            supabase.table("branch_product_availability_evidence")
            .select(
                "id, organization_id, supermarket_id, batch_id, product_id, "
                "observation_kind, availability_status, observed_at, starts_at, "
                "ends_at, source_reference, source_row_number"
            )
            .eq("batch_id", batch["id"])
            .eq("product_id", product)
            .order("id"),
            page_size=1000,
        )
        approval_events = fetch_all_pages(
            supabase.table("operational_evidence_review_events")
            .select("event_type, actor_id, occurred_at, reason, batch_sha256")
            .eq("batch_id", batch["id"])
            .eq("event_type", "approved")
            .order("occurred_at"),
            page_size=1000,
        )
        return build_approved_product_availability_contract(
            branch_id=branch,
            product_id=product,
            start_date=start,
            end_date=end,
            calendar_dates=calendar_dates,
            assortment_dates=assortment_dates,
            batch=batch,
            rows=rows,
            approval_events=approval_events,
        )
    except ProductAvailabilityEvidenceError as error:
        return _unavailable(str(error))
    except Exception:
        return _unavailable(
            "No se pudo verificar la evidencia aprobada bajo los permisos actuales."
        )
