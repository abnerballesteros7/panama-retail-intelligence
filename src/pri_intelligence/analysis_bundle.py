"""Provider-neutral product intelligence bundle over pre-authorized observations.

Pure orchestration only: no database access, auth, network, model provider,
persistence, or activation. Missing days are never imputed.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from src.pri_ai_core.contracts import (
    AnalyticalModel,
    AnalyticalPeriod,
    AnalyticalResult,
    AnalyticalScope,
    DataProvenance,
)
from src.pri_intelligence.anomaly_detection import (
    SalesAnomalyInputError,
    detect_sales_anomalies,
)
from src.pri_intelligence.adapter import build_forecast_analytical_result
from src.pri_intelligence.forecasting import ForecastInputError


def build_product_intelligence_bundle(
    rows: list[dict[str, Any]],
    *,
    organization_id: int | str,
    horizon_days: int = 7,
) -> dict[str, Any]:
    """Combine anomaly screening and baseline forecasting for one product.

    The caller must supply an already-authorized, single-branch/product series
    and a trusted organization identifier. This function does not establish
    tenant membership or source authenticity.
    """
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows debe contener observaciones.")
    if isinstance(organization_id, bool) or not (
        isinstance(organization_id, int) and organization_id > 0
        or isinstance(organization_id, str) and organization_id.strip()
    ):
        raise ValueError("organization_id debe proceder de un contexto confiable.")

    normalized = []
    branch_ids = set()
    product_ids = set()
    dates = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"La fila {index + 1} no es válida.")
        branch_id = row.get("branch_id")
        product_id = row.get("product_id")
        if isinstance(branch_id, bool) or not isinstance(branch_id, int) or branch_id <= 0:
            raise ValueError("branch_id debe ser un entero positivo.")
        if isinstance(product_id, bool) or not isinstance(product_id, int) or product_id <= 0:
            raise ValueError("product_id debe ser un entero positivo.")
        raw_day = row.get("sale_date")
        try:
            parsed_day = date.fromisoformat(raw_day)
        except (TypeError, ValueError):
            raise ValueError(f"La fecha de la fila {index + 1} no es YYYY-MM-DD.") from None
        if parsed_day.isoformat() != raw_day:
            raise ValueError(f"La fecha de la fila {index + 1} no es YYYY-MM-DD.")
        branch_ids.add(branch_id)
        product_ids.add(product_id)
        dates.append(parsed_day)
        normalized.append({
            "branch_id": branch_id,
            "product_id": product_id,
            "sale_date": parsed_day.isoformat(),
            "units_sold": row.get("units_sold"),
        })

    if len(branch_ids) != 1 or len(product_ids) != 1:
        raise ValueError("El análisis debe corresponder a un solo producto y sucursal.")
    if len(set(dates)) != len(dates):
        raise ValueError("Hay fechas duplicadas en la serie.")
    branch_id = next(iter(branch_ids))
    product_id = next(iter(product_ids))
    ordered = sorted(normalized, key=lambda item: item["sale_date"])
    start_date = ordered[0]["sale_date"]
    end_date = ordered[-1]["sale_date"]
    scope = AnalyticalScope(
        scope_type="branch",
        organization_id=organization_id,
        branch_id=branch_id,
        product_id=product_id,
    )
    period = AnalyticalPeriod(
        start_date=start_date,
        end_date=end_date,
        observation_count=len(ordered),
    )

    anomaly = detect_sales_anomalies([
        {"date": item["sale_date"], "units_sold": item["units_sold"]}
        for item in ordered
    ])
    anomaly_result = AnalyticalResult(
        capability="detect_product_sales_anomalies",
        status="success",
        scope=scope,
        period=period,
        unit="units",
        model=AnalyticalModel(
            name="median_mad_observed_days",
            version="1",
            evaluation_method="preceding_observed_days_median_mad",
        ),
        provenance=DataProvenance(
            source="caller_supplied_daily_sales_series",
            classification="caller_supplied_not_verified",
        ),
        payload=anomaly,
        warnings=tuple(anomaly["limitations"]),
    )

    try:
        forecast_result = build_forecast_analytical_result(
            ordered,
            organization_id=organization_id,
            horizon_days=horizon_days,
        ).to_dict()
        forecast_status = forecast_result["status"]
    except ForecastInputError as exc:
        forecast_result = {
            "status": "insufficient_data",
            "reason": str(exc),
            "forecast": [],
            "read_only": True,
        }
        forecast_status = "insufficient_data"

    return {
        "status": (
            "complete" if forecast_status == "experimental"
            else "partial"
        ),
        "scope": {
            "organization_id": organization_id,
            "branch_id": branch_id,
            "product_id": product_id,
        },
        "period": {
            "start_date": start_date,
            "end_date": end_date,
            "observations": len(ordered),
        },
        "anomaly_analysis": anomaly_result.to_dict(),
        "demand_forecast": forecast_result,
        "provenance": {
            "source": "caller_supplied_daily_sales_series",
            "classification": "caller_supplied_not_verified",
        },
        "limitations": [
            "Este bundle no autentica al usuario ni verifica la procedencia POS/ERP.",
            "Las fechas ausentes no se convierten en cero.",
            "Las anomalías no identifican causas.",
            "El pronóstico sigue siendo experimental y requiere evidencia operativa aprobada.",
            "Los resultados no se persisten ni activan modelos.",
        ],
        "read_only": True,
    }
