"""Fail-closed completeness contract for daily sales import evidence.

This pure evaluator compares imported product/day observations with an independently
approved expected scope. It does not authenticate the source file or enable forecasts.
"""
from __future__ import annotations

from datetime import date
from typing import Any


MAX_EXPECTED_OBSERVATIONS = 100_000


def _day(value: Any) -> str:
    if isinstance(value, date):
        return value.isoformat()
    if not isinstance(value, str):
        raise ValueError("sale_date must be an ISO date.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError("sale_date must be an ISO date.") from None
    if parsed.isoformat() != value:
        raise ValueError("sale_date must be an ISO date.")
    return value


def _key(row: Any, *, label: str) -> tuple[int, str]:
    if not isinstance(row, dict):
        raise ValueError(f"{label} must contain objects.")
    product_id = row.get("product_id")
    if isinstance(product_id, bool) or not isinstance(product_id, int) or product_id <= 0:
        raise ValueError(f"{label}.product_id must be a positive integer.")
    return product_id, _day(row.get("sale_date"))


def _unique_keys(rows: Any, *, label: str) -> set[tuple[int, str]]:
    if not isinstance(rows, list):
        raise ValueError(f"{label} must be a list.")
    keys: set[tuple[int, str]] = set()
    for row in rows:
        key = _key(row, label=label)
        if key in keys:
            raise ValueError(f"{label} contains duplicate product/day observations.")
        keys.add(key)
    return keys


def evaluate_daily_sales_import_completeness(
    *,
    expected_observations: list[dict[str, Any]],
    imported_observations: list[dict[str, Any]],
    import_status: str,
    rows_failed: int,
    expected_branch_id: int,
    imported_branch_id: int,
    import_type: str = "daily_sales",
) -> dict[str, Any]:
    """Evaluate exact product/day coverage against an approved external scope.

    Expected observations must already represent dates when the branch was open
    and the product was assorted. Missing rows are missing evidence, never zero.
    """
    result = {
        "status": "unavailable",
        "completeness_verified": False,
        "forecast_eligible": False,
        "expected_observations": 0,
        "received_observations": 0,
        "missing_observations": None,
        "unexpected_observations": None,
        "reason_codes": [],
        "limitations": [
            "This contract verifies scope coverage, not the truthfulness of the source system.",
            "Historical stockout/availability evidence is evaluated separately.",
            "Missing observations are not converted to zero sales.",
        ],
    }
    if (
        isinstance(expected_branch_id, bool)
        or not isinstance(expected_branch_id, int)
        or expected_branch_id <= 0
        or isinstance(imported_branch_id, bool)
        or not isinstance(imported_branch_id, int)
        or imported_branch_id <= 0
    ):
        result["reason_codes"] = ["invalid_branch_scope"]
        return result
    if imported_branch_id != expected_branch_id:
        result["reason_codes"] = ["branch_scope_mismatch"]
        return result
    if import_type != "daily_sales":
        result["reason_codes"] = ["unsupported_import_type"]
        return result
    if import_status != "completed":
        result["reason_codes"] = ["import_not_completed"]
        return result
    if isinstance(rows_failed, bool) or not isinstance(rows_failed, int) or rows_failed < 0:
        result["reason_codes"] = ["invalid_failed_row_count"]
        return result
    try:
        expected = _unique_keys(expected_observations, label="expected_observations")
        received = _unique_keys(imported_observations, label="imported_observations")
    except ValueError:
        result["reason_codes"] = ["invalid_or_duplicate_observations"]
        return result
    if not expected or len(expected) > MAX_EXPECTED_OBSERVATIONS:
        result["reason_codes"] = ["expected_scope_empty_or_too_large"]
        return result

    missing = expected - received
    unexpected = received - expected
    result.update({
        "expected_observations": len(expected),
        "received_observations": len(received),
        "missing_observations": len(missing),
        "unexpected_observations": len(unexpected),
    })
    reasons = []
    if rows_failed:
        reasons.append("import_contains_rejected_rows")
    if missing:
        reasons.append("expected_observations_missing")
    if unexpected:
        reasons.append("unexpected_observations_present")
    if reasons:
        result["status"] = "incomplete"
        result["reason_codes"] = reasons
        return result

    result["status"] = "complete"
    result["completeness_verified"] = True
    result["reason_codes"] = []
    return result
