"""Authenticated, read-only daily_sales evidence loading for PRI Intelligence.

This adapter reports explicit observations and structural coverage only. It
never treats absent rows as zero and never enables forecasting because
historical stockout and source-completeness evidence are not yet available.
"""
from __future__ import annotations

from datetime import date, datetime
from math import isfinite
from typing import Any

from src.db_pagination import fetch_all_pages
from src.pri_ai_core.security import has_permission
from .coverage import CoverageInputError, classify_daily_coverage
from .trusted_evidence import load_approved_operational_evidence_contract


MAX_PERIOD_DAYS = 366


class SalesEvidenceError(ValueError):
    """Raised when sales evidence is malformed or outside the verified scope."""


def _positive_id(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise SalesEvidenceError(f"{field} debe ser un identificador positivo.")
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        raise SalesEvidenceError(f"{field} debe ser un identificador positivo.") from None
    if parsed <= 0 or str(parsed) != str(value):
        raise SalesEvidenceError(f"{field} debe ser un identificador positivo.")
    return parsed


def _day(value: Any, field: str) -> date:
    if isinstance(value, datetime):
        raise SalesEvidenceError(f"{field} debe ser una fecha sin hora.")
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise SalesEvidenceError(f"{field} debe usar YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise SalesEvidenceError(f"{field} debe usar YYYY-MM-DD.") from None
    if parsed.isoformat() != value:
        raise SalesEvidenceError(f"{field} debe usar YYYY-MM-DD.")
    return parsed


def _nonnegative_number(value: Any, field: str) -> float:
    if isinstance(value, bool):
        raise SalesEvidenceError(f"{field} debe ser numérico, finito y no negativo.")
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError):
        raise SalesEvidenceError(f"{field} debe ser numérico, finito y no negativo.") from None
    if not isfinite(parsed) or parsed < 0:
        raise SalesEvidenceError(f"{field} debe ser numérico, finito y no negativo.")
    return parsed


def _unavailable(reason: str) -> dict[str, Any]:
    return {
        "status": "unavailable",
        "sales_evidence_ready": False,
        "forecast_eligible": False,
        "reason": reason,
        "forecast_block_reasons": [
            "stockout_history_not_evaluated",
            "daily_sales_source_completeness_not_attested",
        ],
        "warnings": [
            "La ausencia de una fila diaria no se interpreta como cero ventas.",
            "La fuente consultada es daily_sales; no se mezcla con sales/sale_items POS.",
            "No se habilita el pronóstico sin evidencia histórica de quiebres y completitud de la fuente.",
        ],
    }


def load_daily_sales_coverage_evidence(
    supabase,
    principal: dict[str, Any],
    *,
    branch_id: Any,
    product_id: Any,
    start_date: Any,
    end_date: Any,
) -> dict[str, Any]:
    """Load one branch/product daily_sales series under authenticated RLS.

    The function first obtains the approved operational calendar/assortment
    contract, then reads only daily_sales for the exact branch, product and
    inclusive period. It reports explicit zero rows separately from missing
    observations. This is a coverage diagnostic, not forecast authorization.
    """
    try:
        branch = _positive_id(branch_id, "branch_id")
        product = _positive_id(product_id, "product_id")
        start = _day(start_date, "start_date")
        end = _day(end_date, "end_date")
        if start > end:
            raise SalesEvidenceError("start_date no puede ser posterior a end_date.")
        if (end - start).days + 1 > MAX_PERIOD_DAYS:
            raise SalesEvidenceError("El período no puede superar 366 días.")

        if not has_permission(principal, "sales.read", branch_id=branch):
            raise SalesEvidenceError("El usuario no tiene permiso sales.read en esta sucursal.")

        operational = load_approved_operational_evidence_contract(
            supabase,
            principal,
            branch_id=branch,
            product_id=product,
            start_date=start,
            end_date=end,
        )
        if operational.get("operational_evidence_ready") is not True:
            return _unavailable(
                operational.get("reason") or "No existe evidencia operativa aprobada y completa."
            )

        provenance = operational.get("provenance")
        if not isinstance(provenance, dict):
            raise SalesEvidenceError("El contrato operativo no contiene procedencia verificable.")
        if _positive_id(provenance.get("branch_id"), "provenance.branch_id") != branch:
            raise SalesEvidenceError("La evidencia operativa pertenece a otra sucursal.")
        if _positive_id(provenance.get("product_id"), "provenance.product_id") != product:
            raise SalesEvidenceError("La evidencia operativa pertenece a otro producto.")

        calendar = operational.get("calendar")
        assortment = operational.get("assortment")
        if not isinstance(calendar, dict) or not isinstance(assortment, dict):
            raise SalesEvidenceError("El contrato operativo no contiene calendario y surtido.")
        operating_dates = calendar.get("operating_dates")
        assortment_daily = assortment.get("daily")
        if not isinstance(operating_dates, list) or not isinstance(assortment_daily, list):
            raise SalesEvidenceError("El contrato operativo no contiene fechas diarias válidas.")

        assorted_dates = []
        statuses = {}
        for item in assortment_daily:
            if not isinstance(item, dict) or not isinstance(item.get("date"), str):
                raise SalesEvidenceError("El historial de surtido contiene una fila inválida.")
            day_value = item["date"]
            if day_value in statuses:
                raise SalesEvidenceError("El historial de surtido contiene fechas duplicadas.")
            status = item.get("status")
            if status not in {"assorted", "not_assorted"}:
                raise SalesEvidenceError("El historial de surtido contiene fechas desconocidas.")
            statuses[day_value] = status
            if status == "assorted":
                assorted_dates.append(day_value)
        if set(statuses) != set(operating_dates):
            raise SalesEvidenceError("El calendario y el surtido no cubren las mismas fechas.")

        query = (
            supabase.table("daily_sales")
            .select(
                "supermarket_id, product_id, sale_date, quantity_sold, total_amount, source"
            )
            .eq("supermarket_id", branch)
            .eq("product_id", product)
            .gte("sale_date", start.isoformat())
            .lte("sale_date", end.isoformat())
            .order("sale_date")
        )
        source_rows = fetch_all_pages(query, page_size=1000)

        observations = []
        normalized_rows = []
        seen_dates = set()
        for index, row in enumerate(source_rows):
            if not isinstance(row, dict):
                raise SalesEvidenceError(f"La fila diaria {index + 1} no es válida.")
            if _positive_id(row.get("supermarket_id"), "supermarket_id") != branch:
                raise SalesEvidenceError("La consulta devolvió una sucursal fuera del alcance.")
            if _positive_id(row.get("product_id"), "product_id") != product:
                raise SalesEvidenceError("La consulta devolvió un producto fuera del alcance.")
            day = _day(row.get("sale_date"), f"daily_sales[{index}].sale_date")
            if day < start or day > end:
                raise SalesEvidenceError("La consulta devolvió una fecha fuera del período.")
            if day.isoformat() in seen_dates:
                raise SalesEvidenceError("daily_sales contiene fechas duplicadas.")
            seen_dates.add(day.isoformat())
            units = _nonnegative_number(row.get("quantity_sold"), "quantity_sold")
            revenue = _nonnegative_number(row.get("total_amount"), "total_amount")
            source = row.get("source")
            if not isinstance(source, str) or not source.strip():
                raise SalesEvidenceError("Una observación diaria no identifica su fuente.")
            normalized_rows.append({
                "branch_id": branch,
                "product_id": product,
                "sale_date": day.isoformat(),
                "units_sold": units,
            })
            observations.append({
                "sale_date": day.isoformat(),
                "units_sold": units,
                "revenue": revenue,
                "source": source.strip(),
            })

        coverage = classify_daily_coverage(
            normalized_rows,
            calendar_dates=operating_dates,
            assortment_dates=assorted_dates,
            stockout_dates=(),
            minimum_observations=42,
        )
        structural_ready = coverage.get("status") == "ready_for_baseline"
        coverage["structural_coverage_complete"] = structural_ready
        coverage["stockout_evidence_evaluated"] = False
        coverage["forecast_eligible"] = False
        source_names = sorted({item["source"] for item in observations})
        return {
            "status": "sales_coverage_observed",
            "sales_evidence_loaded": True,
            "sales_evidence_ready": False,
            "forecast_eligible": False,
            "structural_coverage_complete": structural_ready,
            "forecast_block_reasons": [
                "stockout_history_not_evaluated",
                "daily_sales_source_completeness_not_attested",
            ],
            "scope": {
                "branch_id": branch,
                "product_id": product,
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "source_table": "daily_sales",
            },
            "operational_evidence": operational.get("provenance"),
            "coverage": coverage,
            "observations": observations,
            "source_names": source_names,
            "counts": {
                "explicit_rows": len(observations),
                "explicit_zero_days": sum(
                    1 for item in observations if item["units_sold"] == 0
                ),
                "missing_observation_days": coverage["counts"]["missing_observation"],
                "not_assorted_days": coverage["counts"]["not_assorted"],
                "possible_stockout_days": None,
            },
            "warnings": [
                "Una fila explícita con quantity_sold=0 es un cero registrado; una fila ausente sigue siendo desconocida.",
                "La completitud del archivo/origen diario no está acreditada por el esquema actual de importación.",
                "No existe evidencia histórica validada de disponibilidad para descartar quiebres de stock.",
                "Se consulta exclusivamente daily_sales; POS sales/sale_items no se suma ni se concatena.",
                "El resultado no activa ni ejecuta pronósticos.",
            ],
        }
    except (SalesEvidenceError, CoverageInputError) as error:
        return _unavailable(str(error))
    except Exception:
        return _unavailable(
            "No se pudo verificar la serie diaria bajo la sesión autenticada y RLS."
        )
