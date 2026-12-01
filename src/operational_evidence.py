"""Persistent, tenant-scoped operational evidence workspace.

CSV files are validated in memory, then submitted with one atomic RPC call.
PostgreSQL RLS remains active because the RPC executes as SECURITY INVOKER.
Original CSV bytes are not retained; only digest, size and source metadata are.
"""
from __future__ import annotations

import hashlib
from datetime import date, timedelta
from pathlib import PurePosixPath
from typing import Any

import pandas as pd
import streamlit as st

from src.db_pagination import fetch_all_pages
from src.pri_ai_core.security import has_permission
from src.pri_intelligence.evidence_csv import (
    EvidenceCSVError,
    assortment_csv_template,
    calendar_csv_template,
    validate_assortment_evidence_csv,
    validate_calendar_evidence_csv,
)


EVIDENCE_PERMISSION_KEYS = (
    "operational_evidence.read",
    "operational_evidence.submit",
    "operational_evidence.review",
)
SOURCE_CATEGORIES = (
    "branch_manager_attestation",
    "pos_calendar_export",
    "erp_calendar_export",
    "supplier_catalog_export",
    "other_documented_source",
)
STATUS_LABELS = {
    "pending": "Pendiente de revisión",
    "approved": "Aprobada",
    "rejected": "Rechazada",
    "superseded": "Sustituida por una corrección",
    "revoked": "Revocada",
}
KIND_LABELS = {
    "branch_calendar": "Calendario operativo",
    "product_assortment": "Historial de surtido",
}


def _evidence_branches(principal: dict[str, Any]) -> list[dict[str, Any]]:
    """Return active branches with at least one explicit evidence permission."""
    branches = principal.get("branches", []) if isinstance(principal, dict) else []
    result: list[dict[str, Any]] = []
    for branch in branches:
        if (
            not isinstance(branch, dict)
            or branch.get("id") is None
            or branch.get("organization_id") is None
            or branch.get("is_active") is not True
        ):
            continue
        if any(
            has_permission(principal, permission, branch_id=branch["id"])
            for permission in EVIDENCE_PERMISSION_KEYS
        ):
            result.append(branch)
    return result


def _calendar_rows_for_submission(result: dict[str, Any]) -> list[dict[str, Any]]:
    """Map normalized calendar assertions to the database RPC contract."""
    return [
        {
            "business_date": row["date"],
            "operating_status": row["status"],
            "source_reference": row.get("source_reference"),
            "source_row_number": row.get("source_row_number"),
        }
        for row in result["days"]
    ]


def _assortment_rows_for_submission(
    result: dict[str, Any],
    product_id_by_sku: dict[str, int],
) -> list[dict[str, Any]]:
    """Resolve validated branch SKUs to branch product IDs for the RPC."""
    rows: list[dict[str, Any]] = []
    for interval in result["intervals"]:
        sku_key = str(interval["sku"]).strip().casefold()
        product_id = product_id_by_sku.get(sku_key)
        if product_id is None:
            raise ValueError("El SKU validado ya no pertenece al catálogo de la sucursal.")
        rows.append({
            "product_id": int(product_id),
            "assortment_status": interval["status"],
            "effective_start": interval["effective_from"],
            "effective_end": interval["effective_to"],
            "source_reference": interval.get("source_reference"),
            "source_row_number": interval.get("source_row"),
        })
    return rows


def _can_review_batch(principal: dict[str, Any], branch_id: int, batch: dict[str, Any]) -> bool:
    """Enforce the UI separation of duties; PostgreSQL repeats this check."""
    return (
        has_permission(
            principal,
            "operational_evidence.review",
            branch_id=branch_id,
        )
        and str(batch.get("submitted_by") or "") != str(principal.get("user_id") or "")
    )


def _safe_filename(filename: str | None) -> str | None:
    if not filename:
        return None
    normalized = str(filename).replace("\\", "/")
    return PurePosixPath(normalized).name[:255] or None


def _submit_batch(
    supabase,
    *,
    branch: dict[str, Any],
    evidence_kind: str,
    source_category: str,
    source_reference: str,
    filename: str | None,
    content: bytes,
    coverage_start: date,
    coverage_end: date,
    calendar_rows: list[dict[str, Any]] | None = None,
    assortment_rows: list[dict[str, Any]] | None = None,
    supersedes_batch_id: int | None = None,
) -> int:
    """Submit a batch and all normalized rows in one PostgreSQL transaction."""
    params = {
        "p_organization_id": int(branch["organization_id"]),
        "p_supermarket_id": int(branch["id"]),
        "p_evidence_kind": evidence_kind,
        "p_source_category": source_category,
        "p_source_reference": source_reference.strip() or None,
        "p_original_filename": _safe_filename(filename),
        "p_content_sha256": hashlib.sha256(content).hexdigest(),
        "p_byte_size": len(content),
        "p_coverage_start": coverage_start.isoformat(),
        "p_coverage_end": coverage_end.isoformat(),
        "p_calendar_rows": calendar_rows or [],
        "p_assortment_rows": assortment_rows or [],
        "p_supersedes_batch_id": supersedes_batch_id,
    }
    response = supabase.rpc("submit_operational_evidence_batch", params).execute()
    batch_id = getattr(response, "data", None)
    if isinstance(batch_id, list) and batch_id:
        batch_id = batch_id[0]
    if isinstance(batch_id, dict):
        batch_id = batch_id.get("submit_operational_evidence_batch")
    if isinstance(batch_id, bool) or not isinstance(batch_id, int) or batch_id <= 0:
        raise RuntimeError("La base de datos no devolvió el identificador de la evidencia.")
    return batch_id


def _render_calendar_upload(supabase, principal: dict[str, Any], branch: dict[str, Any]) -> None:
    branch_id = int(branch["id"])
    if not has_permission(principal, "operational_evidence.submit", branch_id=branch_id):
        st.info("Tu rol puede consultar evidencia, pero no enviar calendarios.")
        return

    st.markdown("#### Calendario operativo")
    st.caption(
        "Clasifica cada fecha como día esperado de reporte o cierre confirmado. "
        "PRI no infiere fines de semana ni feriados."
    )
    st.download_button(
        "Descargar plantilla de calendario",
        data=calendar_csv_template().encode("utf-8"),
        file_name="pri_calendario_operativo.csv",
        mime="text/csv",
        key=f"pri_evidence_calendar_template_{branch_id}",
    )
    default_start = date.today() - timedelta(days=29)
    period = st.date_input(
        "Período que cubrirá el calendario",
        value=(default_start, date.today()),
        key=f"pri_evidence_calendar_period_{branch_id}",
        format="DD/MM/YYYY",
    )
    source_category = st.selectbox(
        "Tipo de fuente",
        SOURCE_CATEGORIES,
        key=f"pri_evidence_calendar_source_{branch_id}",
    )
    source_reference = st.text_input(
        "Referencia general de la fuente (opcional)",
        max_chars=255,
        key=f"pri_evidence_calendar_reference_{branch_id}",
    )
    uploaded = st.file_uploader(
        "Cargar calendario CSV",
        type=["csv"],
        key=f"pri_evidence_calendar_upload_{branch_id}",
        help="UTF-8, máximo 5 MB. Debe incluir una fila por cada fecha.",
    )
    if uploaded is None:
        st.info("Descarga la plantilla, complétala y carga el archivo para validarlo.")
        return
    if not isinstance(period, (tuple, list)) or len(period) != 2:
        st.warning("Selecciona una fecha inicial y una fecha final.")
        return

    content = uploaded.getvalue()
    try:
        result = validate_calendar_evidence_csv(
            content,
            period_start=period[0],
            period_end=period[1],
        )
    except EvidenceCSVError as error:
        st.error(f"No se pudo validar el calendario: {error}")
        return

    st.success(
        f"Estructura válida: {len(result['days']):,} fechas. "
        f"{result['counts']['expected_reporting_day']:,} días esperados y "
        f"{result['counts']['confirmed_closed']:,} cierres explícitos."
    )
    st.dataframe(pd.DataFrame(result["days"]), use_container_width=True, hide_index=True)
    st.warning(
        "La validación confirma estructura y cobertura, no autenticidad de la fuente. "
        "El envío quedará pendiente de revisión por otro usuario autorizado."
    )

    supersedes_batch_id = _select_correction_batch(
        supabase, branch_id, "branch_calendar",
        f"pri_evidence_correct_calendar_{branch_id}",
    )
    digest = hashlib.sha256(content).hexdigest()
    submitted_key = (
        f"pri_evidence_submitted_{branch_id}_branch_calendar_"
        f"{supersedes_batch_id or 'new'}"
    )
    already_submitted = st.session_state.get(submitted_key) == digest
    if already_submitted:
        st.info("Este mismo archivo ya se envió desde esta sesión.")
    if st.button(
        "Enviar calendario a revisión",
        key=f"pri_evidence_submit_calendar_{branch_id}",
        disabled=already_submitted,
        type="primary",
    ):
        try:
            batch_id = _submit_batch(
                supabase,
                branch=branch,
                evidence_kind="branch_calendar",
                source_category=source_category,
                source_reference=source_reference,
                filename=uploaded.name,
                content=content,
                coverage_start=period[0],
                coverage_end=period[1],
                calendar_rows=_calendar_rows_for_submission(result),
                supersedes_batch_id=supersedes_batch_id,
            )
        except Exception:
            st.error(
                "La base de datos rechazó el envío. Verifica tus permisos, "
                "la sucursal y la integridad del archivo. No se guarda una "
                "evidencia incompleta."
            )
            return
        st.session_state[submitted_key] = digest
        st.success(f"Calendario enviado correctamente. Lote de evidencia #{batch_id}.")
        st.rerun()


def _load_branch_products(supabase, principal: dict[str, Any], branch_id: int) -> list[dict[str, Any]]:
    if not has_permission(principal, "products.read", branch_id=branch_id):
        raise PermissionError("No tienes permiso para consultar el catálogo de esta sucursal.")
    query = (
        supabase.table("products")
        .select("id, sku")
        .eq("supermarket_id", branch_id)
        .order("sku")
    )
    products = fetch_all_pages(query, page_size=1000)
    return [
        row for row in products
        if isinstance(row, dict)
        and row.get("id") is not None
        and isinstance(row.get("sku"), str)
        and row["sku"].strip()
    ]


def _render_assortment_upload(
    supabase,
    principal: dict[str, Any],
    branch: dict[str, Any],
) -> None:
    branch_id = int(branch["id"])
    if not has_permission(principal, "operational_evidence.submit", branch_id=branch_id):
        st.info("Tu rol puede consultar evidencia, pero no enviar historiales de surtido.")
        return

    st.markdown("#### Historial de surtido por producto")
    st.caption(
        "Cada SKU visible en el catálogo de esta sucursal debe tener intervalos "
        "continuos, sin solapamientos ni vacíos, durante toda la cobertura."
    )
    try:
        products = _load_branch_products(supabase, principal, branch_id)
    except Exception:
        st.error(
            "No se pudo consultar el catálogo autorizado de la sucursal. "
            "No se validará el archivo de surtido."
        )
        return

    product_id_by_sku = {
        str(row["sku"]).strip().casefold(): int(row["id"])
        for row in products
    }
    skus = sorted(
        {str(row["sku"]).strip() for row in products},
        key=str.casefold,
    )
    if not skus:
        st.info("La sucursal no tiene SKU visibles para validar el historial de surtido.")
        return

    st.download_button(
        "Descargar plantilla de surtido",
        data=assortment_csv_template().encode("utf-8"),
        file_name="pri_historial_surtido.csv",
        mime="text/csv",
        key=f"pri_evidence_assortment_template_{branch_id}",
    )
    default_start = date.today() - timedelta(days=29)
    coverage = st.date_input(
        "Cobertura histórica del surtido",
        value=(default_start, date.today()),
        key=f"pri_evidence_assortment_period_{branch_id}",
        format="DD/MM/YYYY",
    )
    st.caption(f"Catálogo autorizado consultado: {len(skus):,} SKU.")
    source_category = st.selectbox(
        "Tipo de fuente del surtido",
        SOURCE_CATEGORIES,
        key=f"pri_evidence_assortment_source_{branch_id}",
    )
    source_reference = st.text_input(
        "Referencia general de la fuente (opcional)",
        max_chars=255,
        key=f"pri_evidence_assortment_reference_{branch_id}",
    )
    uploaded = st.file_uploader(
        "Cargar historial de surtido CSV",
        type=["csv"],
        key=f"pri_evidence_assortment_upload_{branch_id}",
        help="UTF-8, máximo 5 MB. No puedes añadir SKU desde el archivo.",
    )
    if uploaded is None:
        st.info("Carga el historial para revisar su cobertura.")
        return
    if not isinstance(coverage, (tuple, list)) or len(coverage) != 2:
        st.warning("Selecciona una fecha inicial y una fecha final.")
        return

    content = uploaded.getvalue()
    try:
        result = validate_assortment_evidence_csv(
            content,
            coverage_start=coverage[0],
            coverage_end=coverage[1],
            expected_skus=skus,
        )
        normalized_rows = _assortment_rows_for_submission(result, product_id_by_sku)
    except (EvidenceCSVError, ValueError) as error:
        st.error(f"No se pudo validar el historial de surtido: {error}")
        return

    st.success(
        f"Estructura válida: {result['sku_count']:,} SKU y "
        f"{len(result['intervals']):,} períodos efectivos."
    )
    st.dataframe(pd.DataFrame(result["intervals"]), use_container_width=True, hide_index=True)
    st.warning(
        "La validación confirma estructura y cobertura del catálogo actual, "
        "no autenticidad de la fuente. El envío quedará pendiente de revisión."
    )

    supersedes_batch_id = _select_correction_batch(
        supabase, branch_id, "product_assortment",
        f"pri_evidence_correct_assortment_{branch_id}",
    )
    digest = hashlib.sha256(content).hexdigest()
    submitted_key = (
        f"pri_evidence_submitted_{branch_id}_product_assortment_"
        f"{supersedes_batch_id or 'new'}"
    )
    already_submitted = st.session_state.get(submitted_key) == digest
    if already_submitted:
        st.info("Este mismo archivo ya se envió desde esta sesión.")
    if st.button(
        "Enviar historial de surtido a revisión",
        key=f"pri_evidence_submit_assortment_{branch_id}",
        disabled=already_submitted,
        type="primary",
    ):
        try:
            batch_id = _submit_batch(
                supabase,
                branch=branch,
                evidence_kind="product_assortment",
                source_category=source_category,
                source_reference=source_reference,
                filename=uploaded.name,
                content=content,
                coverage_start=coverage[0],
                coverage_end=coverage[1],
                assortment_rows=normalized_rows,
                supersedes_batch_id=supersedes_batch_id,
            )
        except Exception:
            st.error(
                "La base de datos rechazó el envío. Verifica tus permisos, "
                "el catálogo de la sucursal y la integridad del archivo. "
                "No se guarda una evidencia incompleta."
            )
            return
        st.session_state[submitted_key] = digest
        st.success(f"Historial de surtido enviado. Lote de evidencia #{batch_id}.")
        st.rerun()


def _select_correction_batch(
    supabase,
    branch_id: int,
    evidence_kind: str,
    key: str,
) -> int | None:
    """Let an authorized submitter link a correction to a prior approved version."""
    try:
        batches = fetch_all_pages(
            supabase.table("operational_evidence_batches")
            .select("id, coverage_start, coverage_end")
            .eq("supermarket_id", branch_id)
            .eq("evidence_kind", evidence_kind)
            .eq("status", "approved")
            .order("submitted_at", desc=True),
            page_size=1000,
        )
    except Exception:
        return None
    if not batches:
        return None
    options: dict[str, int | None] = {"Nueva evidencia": None}
    for batch in batches:
        label = (
            f"Lote #{batch['id']} · "
            f"{batch.get('coverage_start')} a {batch.get('coverage_end')}"
        )
        options[label] = int(batch["id"])
    selected = st.selectbox(
        "¿Esta carga corrige un lote aprobado?",
        list(options),
        key=key,
    )
    return options[selected]


def _fetch_evidence_batches(supabase, branch_id: int) -> list[dict[str, Any]]:
    query = (
        supabase.table("operational_evidence_batches")
        .select(
            "id, organization_id, supermarket_id, evidence_kind, source_category, "
            "source_reference, original_filename, content_sha256, byte_size, "
            "coverage_start, coverage_end, validator_version, status, submitted_by, "
            "submitted_at, reviewed_by, reviewed_at, review_reason, supersedes_batch_id"
        )
        .eq("supermarket_id", branch_id)
        .order("submitted_at", desc=True)
    )
    return fetch_all_pages(query, page_size=1000)


def _record_review_event(
    supabase,
    principal: dict[str, Any],
    batch: dict[str, Any],
    event_type: str,
    reason: str,
) -> None:
    if not reason.strip():
        raise ValueError("Debes indicar el motivo de la decisión.")
    supabase.table("operational_evidence_review_events").insert({
        "organization_id": batch["organization_id"],
        "supermarket_id": batch["supermarket_id"],
        "batch_id": batch["id"],
        "event_type": event_type,
        "actor_id": principal["user_id"],
        "reason": reason.strip(),
        "batch_sha256": batch["content_sha256"],
    }).execute()


def _render_review_controls(
    supabase,
    principal: dict[str, Any],
    branch_id: int,
    batch: dict[str, Any],
) -> None:
    if not has_permission(
        principal, "operational_evidence.review", branch_id=branch_id
    ):
        return

    if str(batch.get("submitted_by")) == str(principal.get("user_id")):
        if batch.get("status") == "pending":
            st.info("No puedes revisar tu propio envío. Otro Owner autorizado debe hacerlo.")
        return

    if batch.get("status") == "pending":
        with st.form(f"pri_evidence_review_form_{batch['id']}"):
            reason = st.text_area(
                "Motivo de aprobación o rechazo",
                max_chars=1000,
                key=f"pri_evidence_review_reason_{batch['id']}",
            )
            approve_col, reject_col = st.columns(2)
            with approve_col:
                approve = st.form_submit_button("Aprobar evidencia", type="primary")
            with reject_col:
                reject = st.form_submit_button("Rechazar evidencia")
        if approve or reject:
            if not reason.strip():
                st.error("El motivo es obligatorio para registrar la decisión.")
                return
            try:
                _record_review_event(
                    supabase,
                    principal,
                    batch,
                    "approved" if approve else "rejected",
                    reason,
                )
            except Exception:
                st.error(
                    "No se pudo registrar la decisión. La base de datos "
                    "volvió a comprobar permisos, identidad y estado del lote."
                )
                return
            st.success("Decisión registrada en el historial de auditoría.")
            st.rerun()

    elif batch.get("status") == "approved":
        with st.form(f"pri_evidence_revoke_form_{batch['id']}"):
            reason = st.text_area(
                "Motivo para revocar esta evidencia aprobada",
                max_chars=1000,
                key=f"pri_evidence_revoke_reason_{batch['id']}",
            )
            revoke = st.form_submit_button("Revocar evidencia")
        if revoke:
            if not reason.strip():
                st.error("El motivo de revocación es obligatorio.")
                return
            try:
                _record_review_event(supabase, principal, batch, "revoked", reason)
            except Exception:
                st.error(
                    "No se pudo revocar la evidencia. La base de datos "
                    "volvió a comprobar permisos, identidad y estado del lote."
                )
                return
            st.success("Evidencia revocada; la decisión quedó auditada.")
            st.rerun()


def _render_batch_details(
    supabase,
    principal: dict[str, Any],
    branch_id: int,
    batch: dict[str, Any],
) -> None:
    st.markdown(f"#### Lote #{batch['id']}")
    st.caption(
        f"{KIND_LABELS.get(batch.get('evidence_kind'), batch.get('evidence_kind'))} · "
        f"{STATUS_LABELS.get(batch.get('status'), batch.get('status'))}"
    )
    metadata = {
        "Fuente": batch.get("source_category"),
        "Referencia": batch.get("source_reference") or "No indicada",
        "Archivo original": batch.get("original_filename") or "No retenido",
        "SHA-256": batch.get("content_sha256"),
        "Tamaño (bytes)": batch.get("byte_size"),
        "Cobertura inicial": batch.get("coverage_start"),
        "Cobertura final": batch.get("coverage_end"),
        "Corrige lote": batch.get("supersedes_batch_id") or "Nueva evidencia",
        "Versión del contrato": batch.get("validator_version"),
        "Enviado": batch.get("submitted_at"),
        "Usuario remitente": batch.get("submitted_by"),
        "Revisado": batch.get("reviewed_at") or "Pendiente",
        "Motivo de revisión": batch.get("review_reason") or "Sin decisión",
    }
    st.dataframe(
        pd.DataFrame([{"Campo": key, "Valor": value} for key, value in metadata.items()]),
        use_container_width=True,
        hide_index=True,
    )

    if batch.get("evidence_kind") == "branch_calendar":
        query = (
            supabase.table("branch_operating_calendar_evidence")
            .select("business_date, operating_status, source_reference, source_row_number")
            .eq("batch_id", batch["id"])
            .order("business_date")
        )
    else:
        query = (
            supabase.table("branch_product_assortment_evidence")
            .select(
                "product_id, assortment_status, effective_start, effective_end, "
                "source_reference, source_row_number"
            )
            .eq("batch_id", batch["id"])
            .order("effective_start")
        )
    try:
        rows = fetch_all_pages(query, page_size=1000)
        if batch.get("evidence_kind") == "product_assortment" and rows:
            products = _load_branch_products(supabase, principal, branch_id)
            sku_by_id = {int(item["id"]): item["sku"] for item in products}
            rows = [
                {**row, "sku": sku_by_id.get(int(row["product_id"]), "SKU no disponible")}
                for row in rows
            ]
        st.markdown("**Afirmaciones normalizadas**")
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        events = fetch_all_pages(
            supabase.table("operational_evidence_review_events")
            .select("event_type, actor_id, occurred_at, reason")
            .eq("batch_id", batch["id"])
            .order("occurred_at"),
            page_size=1000,
        )
        st.markdown("**Historial de revisión**")
        st.dataframe(pd.DataFrame(events), use_container_width=True, hide_index=True)
    except Exception:
        st.error("No se pudo consultar el detalle bajo los permisos actuales.")
        return

    _render_review_controls(supabase, principal, branch_id, batch)


def _render_evidence_history(
    supabase,
    principal: dict[str, Any],
    branch_id: int,
) -> None:
    if not has_permission(
        principal, "operational_evidence.read", branch_id=branch_id
    ):
        st.info("Tu rol no tiene permiso de lectura del historial de evidencia.")
        return
    try:
        batches = _fetch_evidence_batches(supabase, branch_id)
    except Exception:
        st.error("No se pudo consultar el historial de evidencia de esta sucursal.")
        return
    st.markdown("### Historial y revisión")
    if not batches:
        st.info("Esta sucursal todavía no tiene lotes de evidencia registrados.")
        return

    labels = {
        (
            f"#{batch['id']} · "
            f"{KIND_LABELS.get(batch.get('evidence_kind'), batch.get('evidence_kind'))} · "
            f"{STATUS_LABELS.get(batch.get('status'), batch.get('status'))} · "
            f"{batch.get('coverage_start')} a {batch.get('coverage_end')}"
        ): batch
        for batch in batches
    }
    selected = st.selectbox(
        "Seleccionar lote",
        list(labels),
        key=f"pri_evidence_history_batch_{branch_id}",
    )
    _render_batch_details(supabase, principal, branch_id, labels[selected])


def render_operational_evidence_page(supabase, principal: dict[str, Any]) -> None:
    """Render scoped evidence submission, review, and immutable history."""
    branches = _evidence_branches(principal)
    if not branches:
        st.error(
            "No tienes permisos de lectura, envío o revisión de evidencia "
            "en ninguna sucursal activa."
        )
        return

    st.subheader("Evidencia operativa")
    st.write(
        "Registra calendarios de operación e historiales de surtido con "
        "versiones inmutables y revisión por separado antes de utilizarlos "
        "en PRI Intelligence."
    )
    st.info(
        "Los archivos originales no se conservan. PRI guarda el resumen de la "
        "fuente, SHA-256, tamaño, afirmaciones normalizadas y el historial de "
        "decisiones. Un hash no autentica por sí solo el origen del archivo."
    )

    labels = {
        f"{item.get('name') or 'Sucursal'} · #{item['id']}": item
        for item in branches
    }
    selected_label = st.selectbox(
        "Sucursal autorizada",
        list(labels),
        key="pri_evidence_branch_selection",
    )
    branch = labels[selected_label]
    branch_id = int(branch["id"])
    st.caption(
        f"Organización: {branch.get('organization_id')} · "
        f"Sucursal: {branch.get('name') or branch_id}"
    )

    can_submit = has_permission(
        principal, "operational_evidence.submit", branch_id=branch_id
    )
    can_read = has_permission(
        principal, "operational_evidence.read", branch_id=branch_id
    )
    if can_submit:
        calendar_tab, assortment_tab = st.tabs(
            ["Calendario operativo", "Historial de surtido"]
        )
        with calendar_tab:
            _render_calendar_upload(supabase, principal, branch)
        with assortment_tab:
            _render_assortment_upload(supabase, principal, branch)

    if can_read:
        st.divider()
        _render_evidence_history(supabase, principal, branch_id)
