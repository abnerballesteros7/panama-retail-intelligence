"""Historical coverage assessment gated by approved product availability evidence.

This module deliberately assesses coverage only. It never executes a forecast:
approved database review and SHA-256 integrity do not authenticate the external
POS/ERP source, and model evaluation/approval are separate release gates.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from .coverage import CoverageInputError, classify_daily_coverage


def _positive_id(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field} debe ser un entero positivo.")
    return value


def _date_text(value: Any, field: str) -> str:
    if isinstance(value, datetime):
        raise ValueError(f"{field} debe ser una fecha sin hora.")
    if isinstance(value, date):
        return value.isoformat()
    if not isinstance(value, str):
        raise ValueError(f"{field} debe usar YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{field} debe usar YYYY-MM-DD.") from None
    if parsed.isoformat() != value:
        raise ValueError(f"{field} debe usar YYYY-MM-DD.")
    return value


def _blocked(reason: str, *, branch_id: Any, product_id: Any) -> dict[str, Any]:
    return {
        "status": "not_forecastable",
        "reason": reason,
        "branch_id": branch_id,
        "product_id": product_id,
        "availability_evidence_ready": False,
        "forecast_eligible": False,
        "gates": {
            "availability_evidence_complete": False,
            "source_authenticity_verified": False,
            "model_evaluation_approved": False,
            "forecast_eligible": False,
        },
        "coverage": None,
        "forecast": None,
        "warnings": [
            "La falta de evidencia de disponibilidad aprobada bloquea la evaluación.",
            "La aprobación y el SHA-256 no autentican por sí solos el POS/ERP de origen.",
            "Esta función evalúa cobertura histórica; nunca ejecuta pronósticos.",
        ],
    }


def assess_approved_product_historical_coverage(
    rows: list[dict[str, Any]],
    *,
    organization_id: int,
    branch_id: int,
    product_id: int,
    calendar_dates: list[Any],
    assortment_dates: list[Any],
    availability_contract: dict[str, Any] | None,
    minimum_observations: int = 42,
) -> dict[str, Any]:
    """Assess sales coverage only when approved evidence proves daily availability.

    Every assorted operating date must be classified confirmed_available.
    Non-assorted dates must be explicitly classified not_assorted. Missing,
    conflicting, stockout, point-only, out-of-scope, or unapproved evidence
    fails closed. Even complete evidence does not enable a forecast.
    """
    branch = _positive_id(branch_id, "branch_id")
    product = _positive_id(product_id, "product_id")
    organization = _positive_id(organization_id, "organization_id")

    if not isinstance(availability_contract, dict):
        return _blocked("missing_approved_availability_evidence", branch_id=branch, product_id=product)

    try:
        calendar = [_date_text(item, "calendar_dates") for item in calendar_dates]
        assortment = [_date_text(item, "assortment_dates") for item in assortment_dates]
    except (TypeError, ValueError):
        return _blocked("invalid_calendar_or_assortment_dates", branch_id=branch, product_id=product)

    if not calendar or len(calendar) != len(set(calendar)) or len(assortment) != len(set(assortment)):
        return _blocked("invalid_calendar_or_assortment_dates", branch_id=branch, product_id=product)
    if not set(assortment).issubset(set(calendar)):
        return _blocked("invalid_calendar_or_assortment_dates", branch_id=branch, product_id=product)

    if (
        availability_contract.get("status") != "availability_classified"
        or availability_contract.get("availability_evidence_ready") is not True
        or availability_contract.get("forecast_eligible") is not False
        or availability_contract.get("evidence_classification") != "database_approved_immutable"
    ):
        return _blocked("availability_evidence_incomplete_or_untrusted", branch_id=branch, product_id=product)

    classification = availability_contract.get("classification")
    if not isinstance(classification, dict):
        return _blocked("availability_classification_missing", branch_id=branch, product_id=product)
    scope = classification.get("scope")
    if not isinstance(scope, dict) or any(
        scope.get(key) != expected
        for key, expected in (
            ("organization_id", organization),
            ("branch_id", branch),
            ("product_id", product),
            ("timezone", "America/Panama"),
        )
    ):
        return _blocked("availability_evidence_scope_mismatch", branch_id=branch, product_id=product)

    daily = classification.get("daily")
    if not isinstance(daily, list):
        return _blocked("availability_daily_classification_missing", branch_id=branch, product_id=product)
    by_day: dict[str, str] = {}
    for item in daily:
        if not isinstance(item, dict) or not isinstance(item.get("business_date"), str):
            return _blocked("availability_daily_classification_invalid", branch_id=branch, product_id=product)
        day = item["business_date"]
        if day in by_day or item.get("status") not in {
            "confirmed_available", "confirmed_stockout", "possible_stockout", "unknown", "not_assorted"
        }:
            return _blocked("availability_daily_classification_invalid", branch_id=branch, product_id=product)
        try:
            if _date_text(day, "business_date") != day:
                raise ValueError
        except ValueError:
            return _blocked("availability_daily_classification_invalid", branch_id=branch, product_id=product)
        by_day[day] = item["status"]

    if set(by_day) != set(calendar):
        return _blocked("availability_does_not_cover_requested_calendar", branch_id=branch, product_id=product)
    if any(
        by_day[day] != ("confirmed_available" if day in set(assortment) else "not_assorted")
        for day in calendar
    ):
        return _blocked("availability_not_confirmed_for_entire_assortment", branch_id=branch, product_id=product)

    try:
        coverage = classify_daily_coverage(
            rows,
            calendar_dates=calendar,
            assortment_dates=assortment,
            stockout_dates=(),
            minimum_observations=minimum_observations,
        )
    except (CoverageInputError, TypeError, ValueError):
        return _blocked("sales_coverage_input_invalid", branch_id=branch, product_id=product)

    return {
        "status": "historical_coverage_assessed_forecast_blocked",
        "reason": None if coverage["status"] == "ready_for_baseline" else coverage["status"],
        "organization_id": organization,
        "branch_id": branch,
        "product_id": product,
        "availability_evidence_ready": True,
        "forecast_eligible": False,
        "gates": {
            "availability_evidence_complete": True,
            "source_authenticity_verified": False,
            "model_evaluation_approved": False,
            "forecast_eligible": False,
        },
        "coverage": coverage,
        "forecast": None,
        "provenance": availability_contract.get("provenance"),
        "warnings": [
            "La disponibilidad diaria fue clasificada usando un lote aprobado bajo el contrato persistido.",
            "La aprobación y el SHA-256 no autentican por sí solos el sistema POS/ERP de origen.",
            "La autenticidad de la fuente, la evaluación del modelo y su aprobación siguen siendo gates independientes.",
            "Este resultado no ejecuta ni habilita pronósticos.",
        ],
    }
