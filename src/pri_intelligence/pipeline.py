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
from .persistence import persist_evaluation_artifact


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


def run_calendar_assortment_forecast(
    rows: list[dict[str, Any]],
    *,
    branch_id: int,
    product_id: int,
    calendar_assortment_contract: dict[str, Any],
    stockout_dates: list[Any] | None = None,
    horizon_days: int = 7,
    minimum_observations: int = MINIMUM_HISTORY_DAYS,
) -> dict[str, Any]:
    """Run the existing coverage-gated forecast using a normalized evidence contract.

    Accept either the legacy caller-supplied contract or the authenticated
    database-approved operational evidence contract. For database-approved
    evidence, operational_evidence_ready must be true and forecast_eligible
    must remain false until this function evaluates daily sales coverage.
    Unknown assortment dates and incomplete evidence fail closed. This
    experimental forecast does not authenticate the sales source or establish
    commercial readiness. Tenant authorization remains the caller's duty.
    """
    if not isinstance(calendar_assortment_contract, dict):
        raise ValueError("calendar_assortment_contract debe ser un contrato válido.")

    classification = calendar_assortment_contract.get("evidence_classification")
    legacy_contract = (
        classification == "caller_supplied_not_verified"
        and calendar_assortment_contract.get("forecast_eligible") is True
    )
    approved_contract = (
        classification == "database_approved_immutable"
        and calendar_assortment_contract.get("operational_evidence_ready") is True
        and calendar_assortment_contract.get("forecast_eligible") is False
        and calendar_assortment_contract.get("forecast_block_reason")
        == "sales_coverage_not_evaluated"
    )
    if (
        calendar_assortment_contract.get("status") != "complete"
        or not (legacy_contract or approved_contract)
    ):
        return {
            "status": "not_forecastable",
            "reason": "incomplete_calendar_or_assortment_evidence",
            "branch_id": branch_id,
            "product_id": product_id,
            "calendar_assortment": calendar_assortment_contract,
            "coverage": None,
            "forecast": None,
        }

    calendar = calendar_assortment_contract.get("calendar")
    assortment = calendar_assortment_contract.get("assortment")
    if not isinstance(calendar, dict) or not isinstance(assortment, dict):
        raise ValueError("El contrato requiere calendar y assortment.")
    operating_dates = calendar.get("operating_dates")
    daily_assortment = assortment.get("daily")
    if not isinstance(operating_dates, list) or not isinstance(daily_assortment, list):
        raise ValueError("El contrato requiere operating_dates y assortment.daily.")

    if len(operating_dates) != len(set(operating_dates)):
        raise ValueError("El contrato contiene fechas operativas duplicadas.")
    statuses: dict[str, str] = {}
    for item in daily_assortment:
        if not isinstance(item, dict) or not isinstance(item.get("date"), str):
            raise ValueError("El contrato contiene un estado diario de surtido inválido.")
        day = item["date"]
        status = item.get("status")
        if day in statuses:
            raise ValueError("El contrato contiene fechas de surtido duplicadas.")
        if status not in {"assorted", "not_assorted", "unknown_assortment"}:
            raise ValueError("El contrato contiene un estado de surtido desconocido.")
        statuses[day] = status

    if set(statuses) != set(operating_dates):
        raise ValueError("El calendario y el historial de surtido no cubren las mismas fechas.")
    if any(status == "unknown_assortment" for status in statuses.values()):
        return {
            "status": "not_forecastable",
            "reason": "unknown_assortment_history",
            "branch_id": branch_id,
            "product_id": product_id,
            "calendar_assortment": calendar_assortment_contract,
            "coverage": None,
            "forecast": None,
        }

    assorted_dates = [
        day for day in operating_dates if statuses[day] == "assorted"
    ]
    result = run_covered_product_forecast(
        rows,
        branch_id=branch_id,
        product_id=product_id,
        calendar_dates=operating_dates,
        assortment_dates=assorted_dates,
        stockout_dates=stockout_dates,
        horizon_days=horizon_days,
        minimum_observations=minimum_observations,
    )
    result["calendar_assortment"] = calendar_assortment_contract
    return result



def run_and_persist_calendar_assortment_forecast(
    supabase: Any,
    rows: list[dict[str, Any]],
    *,
    branch_id: int,
    product_id: int,
    calendar_assortment_contract: dict[str, Any],
    stockout_dates: list[Any] | None = None,
    horizon_days: int = 7,
    minimum_observations: int = MINIMUM_HISTORY_DAYS,
    allow_unverified_experimental_persistence: bool = False,
    source_revision: str | None = None,
    dependency_lock_sha256: str | None = None,
    runtime_python: str | None = None,
    container_image_digest: str | None = None,
) -> dict[str, Any]:
    """Run the evidence-gated forecast and persist only an eligible evaluation.

    The supplied Supabase client must belong to the authenticated user. The
    database independently derives actor/organization and checks branch access.
    Ineligible coverage never triggers an RPC or a database write. A legacy
    caller-supplied, unverified evidence contract also requires an explicit
    opt-in because persistence is experimental and not operational approval.
    """
    if not isinstance(allow_unverified_experimental_persistence, bool):
        raise ValueError("allow_unverified_experimental_persistence debe ser booleano.")

    result = run_calendar_assortment_forecast(
        rows,
        branch_id=branch_id,
        product_id=product_id,
        calendar_assortment_contract=calendar_assortment_contract,
        stockout_dates=stockout_dates,
        horizon_days=horizon_days,
        minimum_observations=minimum_observations,
    )
    if result.get("status") != "experimental_forecast":
        return {
            **result,
            "evaluation_artifact": {
                "status": "skipped",
                "reason": "forecast_not_eligible",
            },
        }

    classification = calendar_assortment_contract.get("evidence_classification")
    if (
        classification == "caller_supplied_not_verified"
        and not allow_unverified_experimental_persistence
    ):
        return {
            **result,
            "evaluation_artifact": {
                "status": "skipped",
                "reason": "unverified_experimental_persistence_requires_opt_in",
            },
        }

    forecast_result = result.get("forecast")
    artifact_id = persist_evaluation_artifact(
        supabase,
        branch_id=branch_id,
        product_id=product_id,
        result=forecast_result,
        source_revision=source_revision,
        dependency_lock_sha256=dependency_lock_sha256,
        runtime_python=runtime_python,
        container_image_digest=container_image_digest,
    )
    return {
        **result,
        "evaluation_artifact": {
            "status": "persisted",
            "id": artifact_id,
            "result_fingerprint": forecast_result[
                "result_fingerprint"
            ]["value"],
        },
    }
