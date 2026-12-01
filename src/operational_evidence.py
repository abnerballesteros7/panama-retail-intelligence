"""Streamlit review UI for untrusted branch operational evidence CSV files.

This page validates uploads in memory only. It never persists evidence or
marks it trusted. Branch scope and permissions are resolved from the current
authenticated principal, not from uploaded file contents.
"""
from __future__ import annotations

from datetime import date, timedelta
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


def _manageable_branches(principal: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        branch
        for branch in principal.get("branches", [])
        if isinstance(branch, dict)
        and branch.get("id") is not None
        and branch.get("is_active") is True
        and has_permission(
            principal,
            "branches.manage",
            organization_id=branch.get("organization_id"),
        )
    ]


def _render_calendar_upload() -> None:
    st.markdown("#### Calendario operativo")
    st.caption(
        "Clasifica cada fecha del período como día esperado de reporte o "
        "cierre confirmado. No se infieren fines de semana ni feriados."
    )
    st.download_button(
        "Descargar plantilla de calendario",
        data=calendar_csv_template().encode("utf-8"),
        file_name="pri_calendario_operativo.csv",
        mime="text/csv",
        key="pri_evidence_calendar_template",
    )
    default_start = date.today() - timedelta(days=29)
    period = st.date_input(
        "Período que cubrirá el calendario",
        value=(default_start, date.today()),
        key="pri_evidence_calendar_period",
        format="DD/MM/YYYY",
    )
    uploaded = st.file_uploader(
        "Cargar calendario CSV",
        type=["csv"],
        key="pri_evidence_calendar_upload",
        help="UTF-8, máximo 5 MB. Debe incluir una fila por cada fecha.",
    )
    if uploaded is None:
        st.info("Descarga la plantilla, complétala y carga el archivo para validarlo.")
        return
    if not isinstance(period, (tuple, list)) or len(period) != 2:
        st.warning("Selecciona una fecha inicial y una fecha final.")
        return
    try:
        result = validate_calendar_evidence_csv(
            uploaded.getvalue(),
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
        "Evidencia no verificada. Esta vista previa no confirma la autenticidad "
        "de la fuente ni guarda o aprueba el archivo."
    )


def _render_assortment_upload(\n    supabase, principal: dict[str, Any], branch: dict[str, Any]\n) -> None:
    st.markdown("#### Historial de surtido por producto")
    st.caption(
        "Cada SKU del catálogo autorizado de esta sucursal debe tener períodos "
        "continuos, sin solapamientos ni vacíos."
    )
    try:
        if not has_permission(
            principal,
            "products.read",
            branch_id=branch["id"],
        ):
            st.info(
                "Tu rol puede administrar la evidencia, pero no tiene permiso "
                "para consultar el catálogo de productos de esta sucursal. "
                "El historial de surtido no está disponible."
            )
            return
        query = (
            supabase.table("products")
            .select("sku")
            .eq("supermarket_id", branch["id"])
            .order("sku")
        )
        products = fetch_all_pages(query, page_size=1000)
        skus = sorted({
            str(row.get("sku")).strip()
            for row in products
            if isinstance(row, dict) and row.get("sku")
        })
    except Exception:
        st.error(
            "No se pudo consultar el catálogo autorizado de la sucursal. "
            "No se validará el archivo de surtido."
        )
        return

    if not skus:
        st.info("La sucursal no tiene SKU visibles para validar el historial de surtido.")
        return

    st.download_button(
        "Descargar plantilla de surtido",
        data=assortment_csv_template().encode("utf-8"),
        file_name="pri_historial_surtido.csv",
        mime="text/csv",
        key=f"pri_evidence_assortment_template_{branch['id']}",
    )
    default_start = date.today() - timedelta(days=29)
    coverage = st.date_input(
        "Cobertura histórica del surtido",
        value=(default_start, date.today()),
        key=f"pri_evidence_assortment_period_{branch['id']}",
        format="DD/MM/YYYY",
    )
    st.caption(f"Catálogo autorizado consultado: {len(skus):,} SKU.")
    uploaded = st.file_uploader(
        "Cargar historial de surtido CSV",
        type=["csv"],
        key=f"pri_evidence_assortment_upload_{branch['id']}",
        help="UTF-8, máximo 5 MB. No puedes añadir SKU desde el archivo.",
    )
    if uploaded is None:
        st.info("Carga el historial para revisar su cobertura.")
        return
    if not isinstance(coverage, (tuple, list)) or len(coverage) != 2:
        st.warning("Selecciona una fecha inicial y una fecha final.")
        return
    try:
        result = validate_assortment_evidence_csv(
            uploaded.getvalue(),
            coverage_start=coverage[0],
            coverage_end=coverage[1],
            expected_skus=skus,
        )
    except EvidenceCSVError as error:
        st.error(f"No se pudo validar el historial de surtido: {error}")
        return
    st.success(
        f"Estructura válida: {result['sku_count']:,} SKU y "
        f"{len(result['intervals']):,} períodos efectivos."
    )
    st.dataframe(
        pd.DataFrame(result["intervals"]),
        use_container_width=True,
        hide_index=True,
    )
    st.warning(
        "Evidencia no verificada. Esta vista previa no confirma la autenticidad "
        "de la fuente ni guarda o aprueba el archivo."
    )


def render_operational_evidence_page(supabase, principal: dict[str, Any]) -> None:
    """Render in-memory evidence validation for branches manageable by Owner."""
    branches = _manageable_branches(principal)
    if not branches:
        st.error(
            "No tienes permiso para administrar evidencia operativa en "
            "ninguna sucursal activa de tu organización."
        )
        return

    st.subheader("Evidencia operativa")
    st.write(
        "Carga el calendario de operación y el historial de surtido para "
        "revisar si la información histórica está completa antes de utilizarla "
        "en análisis de PRI Intelligence."
    )
    st.info(
        "Por ahora, PRI valida y muestra una vista previa en memoria. "
        "No almacena archivos, no registra aprobaciones y no habilita pronósticos."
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
    st.caption(
        f"Organización: {branch.get('organization_id')} · "
        f"Sucursal: {branch.get('name') or branch['id']}"
    )
    st.divider()
    _render_calendar_upload()
    st.divider()
    _render_assortment_upload(supabase, principal, branch)
