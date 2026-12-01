"""Authenticated daily-sales import completeness adapter.

The adapter compares immutable import snapshots with the full approved
branch-calendar/product-assortment scope. It is read-only and fail-closed.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from src.db_pagination import fetch_all_pages
from src.pri_ai_core.security import has_permission
from .import_completeness import (
    MAX_EXPECTED_OBSERVATIONS,
    evaluate_daily_sales_import_completeness,
)
from .trusted_evidence import (
    _approval_events_for_batch,
    _approved_batches_for_period,
    _validate_approved_batch,
    _validate_assortment_rows,
    _validate_calendar_rows,
)

MAX_IMPORT_ROWS = 10_000
MAX_PERIOD_DAYS = 366


class ImportProvenanceError(ValueError):
    """Raised when an import or its approved scope cannot be verified."""


def _positive_id(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise ImportProvenanceError(f"{field} debe ser un identificador positivo.")
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        raise ImportProvenanceError(f"{field} debe ser un identificador positivo.") from None
    if parsed <= 0 or str(parsed) != str(value):
        raise ImportProvenanceError(f"{field} debe ser un identificador positivo.")
    return parsed


def _day(value: Any, field: str) -> date:
    if isinstance(value, datetime):
        raise ImportProvenanceError(f"{field} debe ser una fecha sin hora.")
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise ImportProvenanceError(f"{field} debe usar YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ImportProvenanceError(f"{field} debe usar YYYY-MM-DD.") from None
    if parsed.isoformat() != value:
        raise ImportProvenanceError(f"{field} debe usar YYYY-MM-DD.")
    return parsed


def _unavailable(reason: str) -> dict[str, Any]:
    return {
        "status": "unavailable",
        "completeness_verified": False,
        "forecast_eligible": False,
        "reason": reason,
        "reason_codes": ["import_provenance_unavailable"],
        "limitations": [
            "La aprobación del calendario y surtido no autentica por sí sola el sistema de origen.",
            "La evidencia histórica de quiebres de stock se evalúa por separado.",
            "Las filas ausentes nunca se convierten en ventas cero.",
        ],
    }


def _load_import(supabase, import_id: int, branch_id: int) -> dict[str, Any]:
    response = (
        supabase.table("csv_imports")
        .select(
            "id, supermarket_id, uploaded_by, import_type, status, "
            "rows_processed, rows_failed, coverage_start, coverage_end"
        )
        .eq("id", import_id)
        .eq("supermarket_id", branch_id)
        .limit(2)
        .execute()
    )
    rows = response.data or []
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ImportProvenanceError("La importación no existe o no es única dentro de la sucursal.")
    return rows[0]


def _load_import_observations(
    supabase, *, import_id: int, branch_id: int
) -> list[dict[str, Any]]:
    query = (
        supabase.table("daily_sales_import_observations")
        .select(
            "import_id, supermarket_id, product_id, sale_date, quantity_sold, "
            "total_amount, source_row_number, created_by"
        )
        .eq("import_id", import_id)
        .eq("supermarket_id", branch_id)
        .order("source_row_number")
    )
    rows = fetch_all_pages(query, page_size=1000)
    if len(rows) > MAX_IMPORT_ROWS:
        raise ImportProvenanceError("La importación excede el límite verificable de filas.")
    return rows


def _load_expected_scope(
    supabase, *, branch_id: int, start: date, end: date
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    calendar_batches = _approved_batches_for_period(
        supabase, branch_id=branch_id, evidence_kind="branch_calendar",
        start=start, end=end,
    )
    assortment_batches = _approved_batches_for_period(
        supabase, branch_id=branch_id, evidence_kind="product_assortment",
        start=start, end=end,
    )
    if len(calendar_batches) != 1 or len(assortment_batches) != 1:
        raise ImportProvenanceError(
            "Se requiere exactamente un lote aprobado y no ambiguo de calendario y surtido."
        )

    calendar_batch = calendar_batches[0]
    assortment_batch = assortment_batches[0]
    calendar_events = _approval_events_for_batch(supabase, int(calendar_batch["id"]))
    assortment_events = _approval_events_for_batch(supabase, int(assortment_batch["id"]))
    _validate_approved_batch(
        calendar_batch, branch_id=branch_id, evidence_kind="branch_calendar",
        start=start, end=end, approval_events=calendar_events,
    )
    _validate_approved_batch(
        assortment_batch, branch_id=branch_id, evidence_kind="product_assortment",
        start=start, end=end, approval_events=assortment_events,
    )
    if calendar_batch.get("organization_id") != assortment_batch.get("organization_id"):
        raise ImportProvenanceError("El calendario y el surtido pertenecen a organizaciones distintas.")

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
        .order("product_id")
        .order("effective_start"),
        page_size=1000,
    )

    operating_dates, _closed_dates = _validate_calendar_rows(
        calendar_rows, start=start, end=end
    )
    if not isinstance(assortment_rows, list) or any(
        not isinstance(row, dict) for row in assortment_rows
    ):
        raise ImportProvenanceError("El historial de surtido contiene filas inválidas.")
    product_rows_by_id: dict[int, list[dict[str, Any]]] = {}
    for row in assortment_rows:
        product_id = _positive_id(row.get("product_id"), "assortment.product_id")
        interval_start = _day(row.get("effective_start"), "assortment.effective_start")
        interval_end = _day(row.get("effective_end"), "assortment.effective_end")
        if interval_end < interval_start:
            raise ImportProvenanceError("El historial de surtido contiene un intervalo invertido.")
        if interval_start <= end and interval_end >= start:
            product_rows_by_id.setdefault(product_id, []).append(row)

    product_ids = sorted(product_rows_by_id)
    if not product_ids:
        raise ImportProvenanceError("El lote aprobado no declara productos para el período.")

    expected: list[dict[str, Any]] = []
    operating = set(operating_dates)
    for product_id in product_ids:
        product_rows = product_rows_by_id[product_id]
        active_periods = _validate_assortment_rows(
            product_rows, branch_product_id=product_id, start=start, end=end
        )
        for period in active_periods:
            period_start = date.fromisoformat(period["start_date"])
            period_end = date.fromisoformat(period["end_date"])
            cursor = max(start, period_start)
            final_day = min(end, period_end)
            while cursor <= final_day:
                if cursor.isoformat() in operating:
                    expected.append({
                        "product_id": product_id,
                        "sale_date": cursor.isoformat(),
                    })
                    if len(expected) > MAX_EXPECTED_OBSERVATIONS:
                        raise ImportProvenanceError("El alcance aprobado excede el límite de observaciones.")
                cursor += timedelta(days=1)

    if not expected:
        raise ImportProvenanceError("El alcance aprobado no contiene observaciones esperadas.")
    provenance = {
        "calendar_batch_id": calendar_batch["id"],
        "calendar_sha256": calendar_batch["content_sha256"],
        "assortment_batch_id": assortment_batch["id"],
        "assortment_sha256": assortment_batch["content_sha256"],
        "organization_id": calendar_batch["organization_id"],
    }
    return expected, provenance


def load_daily_sales_import_completeness(
    supabase,
    principal: dict[str, Any],
    *,
    branch_id: Any,
    import_id: Any,
) -> dict[str, Any]:
    """Verify one completed daily-sales import against approved full-branch scope.

    Reads are made with the caller's authenticated Supabase client and RLS.
    No database writes, synthetic zero rows, source-authenticity claims, or
    forecast activation occur here.
    """
    try:
        branch = _positive_id(branch_id, "branch_id")
        import_key = _positive_id(import_id, "import_id")
        for permission in ("imports.read", "sales.read", "operational_evidence.read"):
            if not has_permission(principal, permission, branch_id=branch):
                raise ImportProvenanceError(f"Falta el permiso {permission} en esta sucursal.")

        import_row = _load_import(supabase, import_key, branch)
        if _positive_id(import_row.get("supermarket_id"), "supermarket_id") != branch:
            raise ImportProvenanceError("La importación pertenece a otra sucursal.")
        if _positive_id(import_row.get("id"), "import.id") != import_key:
            raise ImportProvenanceError("El identificador de importación no coincide.")
        if import_row.get("import_type") != "daily_sales":
            raise ImportProvenanceError("La importación no es de ventas diarias.")
        if import_row.get("status") != "completed":
            raise ImportProvenanceError("La importación todavía no está completada.")

        start = _day(import_row.get("coverage_start"), "coverage_start")
        end = _day(import_row.get("coverage_end"), "coverage_end")
        if start > end or (end - start).days + 1 > MAX_PERIOD_DAYS:
            raise ImportProvenanceError("El período declarado es inválido o supera 366 días.")

        rows_processed = import_row.get("rows_processed")
        rows_failed = import_row.get("rows_failed")
        if (
            isinstance(rows_processed, bool) or not isinstance(rows_processed, int)
            or rows_processed < 0 or rows_processed > MAX_IMPORT_ROWS
            or isinstance(rows_failed, bool) or not isinstance(rows_failed, int)
            or rows_failed < 0
        ):
            raise ImportProvenanceError("Los contadores de filas de la importación no son válidos.")

        observations = _load_import_observations(
            supabase, import_id=import_key, branch_id=branch
        )
        if len(observations) != rows_processed:
            raise ImportProvenanceError("El número de snapshots no coincide con rows_processed.")

        uploader = str(import_row.get("uploaded_by") or "")
        imported = []
        seen_source_rows = set()
        for index, row in enumerate(observations):
            if not isinstance(row, dict):
                raise ImportProvenanceError(f"La observación {index + 1} no es válida.")
            if _positive_id(row.get("import_id"), "observation.import_id") != import_key:
                raise ImportProvenanceError("Una observación pertenece a otra importación.")
            if _positive_id(row.get("supermarket_id"), "observation.supermarket_id") != branch:
                raise ImportProvenanceError("Una observación pertenece a otra sucursal.")
            if str(row.get("created_by") or "") != uploader or not uploader:
                raise ImportProvenanceError("La identidad de una observación no coincide con el cargador.")
            source_row = row.get("source_row_number")
            if isinstance(source_row, bool) or not isinstance(source_row, int) or source_row < 2 or source_row > 10001:
                raise ImportProvenanceError("Una observación tiene número de fila de origen inválido.")
            if source_row in seen_source_rows:
                raise ImportProvenanceError("La importación contiene números de fila de origen duplicados.")
            seen_source_rows.add(source_row)
            product = _positive_id(row.get("product_id"), "observation.product_id")
            sale_day = _day(row.get("sale_date"), "observation.sale_date")
            if sale_day < start or sale_day > end:
                raise ImportProvenanceError("Una observación queda fuera del período declarado.")
            imported.append({"product_id": product, "sale_date": sale_day.isoformat()})

        expected, scope_provenance = _load_expected_scope(
            supabase, branch_id=branch, start=start, end=end
        )
        result = evaluate_daily_sales_import_completeness(
            expected_observations=expected,
            imported_observations=imported,
            import_status=import_row["status"],
            rows_failed=rows_failed,
            expected_branch_id=branch,
            imported_branch_id=branch,
            import_type=import_row["import_type"],
        )
        result.update({
            "import_id": import_key,
            "branch_id": branch,
            "coverage_start": start.isoformat(),
            "coverage_end": end.isoformat(),
            "rows_processed": rows_processed,
            "rows_failed": rows_failed,
            "provenance": scope_provenance,
            "forecast_eligible": False,
            "limitations": result.get("limitations", []) + [
                "La evidencia de importación demuestra qué filas se recibieron, no que el ERP haya exportado todos los datos.",
                "La evidencia histórica de quiebres de stock no se evalúa en este contrato.",
            ],
        })
        return result
    except ImportProvenanceError as error:
        return _unavailable(str(error))
    except Exception:
        return _unavailable(
            "No se pudo verificar la importación y su alcance bajo la sesión autenticada y RLS."
        )
