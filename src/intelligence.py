"""Operational intelligence workspace for tenant-scoped retail analysis.

All data is read through the authenticated Supabase client and filtered by
explicit branch permissions. No forecasts are generated and no records are
written by this module.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd
import streamlit as st

from src.db_pagination import fetch_all_pages
from src.pri_ai_core.security import has_permission


def _read_rows(
    supabase: Any,
    table: str,
    columns: str,
    branch_ids: list[int],
    *,
    date_column: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    order_column: str | None = None,
) -> list[dict[str, Any]]:
    if not branch_ids:
        return []
    query = supabase.table(table).select(columns).in_("supermarket_id", branch_ids)
    if date_column and start_date:
        query = query.gte(date_column, start_date.isoformat())
    if date_column and end_date:
        query = query.lte(date_column, end_date.isoformat())
    if order_column:
        query = query.order(order_column, desc=True)
    return fetch_all_pages(query, page_size=1000)


def _branch_label(branch: dict[str, Any]) -> str:
    return f"{branch.get('name') or 'Sucursal'} · #{branch['id']}"


def _money(value: float) -> str:
    return f"$ {value:,.2f}"


def _render_sales_analysis(supabase: Any, branch_ids: list[int], start: date, end: date) -> None:
    rows = _read_rows(
        supabase, "daily_sales",
        "sale_date, quantity_sold, total_amount, supermarket_id",
        branch_ids, date_column="sale_date", start_date=start, end_date=end,
        order_column="sale_date",
    )
    if not rows:
        st.info("No hay ventas diarias registradas en el período y sucursales seleccionados. Importa evidencia POS válida para habilitar este análisis.")
        return
    frame = pd.DataFrame(rows)
    for column in ("quantity_sold", "total_amount"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce").fillna(0)
    revenue = float(frame["total_amount"].sum())
    units = float(frame["quantity_sold"].sum())
    a, b, c = st.columns(3)
    a.metric("Ingresos registrados", _money(revenue))
    b.metric("Unidades vendidas", f"{units:,.0f}")
    c.metric("Registros diarios", f"{len(frame):,}")
    frame["sale_date"] = pd.to_datetime(frame["sale_date"], errors="coerce")
    frame = frame.dropna(subset=["sale_date"]).copy()
    frame["Fecha"] = frame["sale_date"].dt.date
    trend = frame.groupby("Fecha", as_index=False).agg(
        Ingresos=("total_amount", "sum"), Unidades=("quantity_sold", "sum")
    )
    if not trend.empty:
        st.subheader("Evolución diaria")
        st.line_chart(trend.set_index("Fecha")[["Ingresos"]])
        st.dataframe(trend, use_container_width=True, hide_index=True)
    if len(branch_ids) > 1:
        by_branch = frame.groupby("supermarket_id", as_index=False).agg(
            Ingresos=("total_amount", "sum"), Unidades=("quantity_sold", "sum")
        )
        st.subheader("Comparación por sucursal")
        st.dataframe(by_branch, use_container_width=True, hide_index=True)


def _render_inventory_analysis(
    supabase: Any, branch_ids: list[int], product_read_branch_ids: list[int]
) -> None:
    rows = _read_rows(
        supabase, "inventory",
        "product_id, stock_quantity, minimum_stock, updated_at, supermarket_id",
        branch_ids, order_column="updated_at",
    )
    if not rows:
        st.info("No hay existencias registradas en las sucursales seleccionadas. Carga un inventario válido para ejecutar este análisis.")
        return
    frame = pd.DataFrame(rows)
    frame["stock_quantity"] = pd.to_numeric(frame["stock_quantity"], errors="coerce")
    frame["minimum_stock"] = pd.to_numeric(frame["minimum_stock"], errors="coerce")
    frame["Estado"] = frame.apply(
        lambda row: "Reponer"
        if pd.notna(row["stock_quantity"]) and pd.notna(row["minimum_stock"])
        and row["stock_quantity"] <= row["minimum_stock"] else "Disponible",
        axis=1,
    )
    low = int((frame["Estado"] == "Reponer").sum())
    a, b, c = st.columns(3)
    a.metric("Registros de inventario", f"{len(frame):,}")
    b.metric("Alertas de reposición", f"{low:,}")
    c.metric("Disponibles", f"{len(frame) - low:,}")
    products = _read_rows(
        supabase, "products", "id, name, sku, supermarket_id", product_read_branch_ids,
    )
    names = {int(item["id"]): item.get("name") or f"Producto #{item['id']}" for item in products}
    frame["Producto"] = frame["product_id"].map(names).fillna(
        frame["product_id"].map(lambda value: f"Producto #{value}")
    )
    st.subheader("Existencias y alertas")
    st.dataframe(
        frame[["supermarket_id", "Producto", "stock_quantity", "minimum_stock", "Estado", "updated_at"]],
        use_container_width=True, hide_index=True,
    )
    st.caption("Una alerta significa que la existencia registrada está en o por debajo del mínimo configurado; no constituye una orden automática de compra.")


def _render_product_analysis(supabase: Any, branch_ids: list[int]) -> None:
    rows = _read_rows(
        supabase, "products",
        "id, supermarket_id, sku, barcode, name, brand, category, unit, is_active, created_at",
        branch_ids, order_column="name",
    )
    if not rows:
        st.info("No hay productos registrados en las sucursales seleccionadas. Importa o registra el catálogo para analizarlo.")
        return
    frame = pd.DataFrame(rows)
    a, b, c = st.columns(3)
    a.metric("Productos visibles", f"{len(frame):,}")
    c.metric("Productos activos", f"{int(frame['is_active'].eq(True).sum()):,}")
    b.metric("Categorías identificadas", f"{frame['category'].dropna().nunique():,}")
    search = st.text_input("Buscar producto, SKU o código de barras", key="pri_intelligence_product_search")
    if search.strip():
        mask = frame.astype(str).apply(
            lambda column: column.str.contains(search.strip(), case=False, na=False, regex=False)
        ).any(axis=1)
        frame = frame[mask]
    st.dataframe(frame, use_container_width=True, hide_index=True)


def _render_branch_comparison(
    supabase: Any, branches: list[dict[str, Any]], start: date, end: date
) -> None:
    if len(branches) < 2:
        st.info("Selecciona al menos dos sucursales en el selector general para compararlas.")
        return
    rows = _read_rows(
        supabase, "daily_sales",
        "sale_date, quantity_sold, total_amount, supermarket_id",
        [int(branch["id"]) for branch in branches],
        date_column="sale_date", start_date=start, end_date=end,
    )
    if not rows:
        st.info("No hay ventas registradas para comparar en el período seleccionado.")
        return
    frame = pd.DataFrame(rows)
    frame["total_amount"] = pd.to_numeric(frame["total_amount"], errors="coerce").fillna(0)
    frame["quantity_sold"] = pd.to_numeric(frame["quantity_sold"], errors="coerce").fillna(0)
    result = frame.groupby("supermarket_id", as_index=False).agg(
        Ingresos=("total_amount", "sum"), Unidades=("quantity_sold", "sum")
    )
    labels = {
        int(item["id"]): item.get("name") or f"Sucursal #{item['id']}"
        for item in branches
    }
    result["Sucursal"] = result["supermarket_id"].map(labels).fillna(
        result["supermarket_id"].map(lambda value: f"Sucursal #{value}")
    )
    result = result[["Sucursal", "Ingresos", "Unidades"]].sort_values("Ingresos", ascending=False)
    st.subheader("Rendimiento por sucursal")
    st.bar_chart(result.set_index("Sucursal")[["Ingresos"]])
    st.dataframe(result, use_container_width=True, hide_index=True)


def render_intelligence_page(
    supabase: Any,
    principal: dict[str, Any],
    selected_branches: list[dict[str, Any]],
) -> None:
    """Render actionable analyses using only the active user's authorized scope."""
    st.markdown("## ✦ PRI Intelligence")
    st.caption("Centro de análisis comercial y operativo · resultados basados en registros reales")
    allowed = [
        branch for branch in selected_branches
        if isinstance(branch, dict)
        and branch.get("is_active") is True
        and isinstance(branch.get("id"), int)
    ]
    if not allowed:
        st.info("No hay sucursales activas disponibles en tu alcance.")
        return

    permissions_by_branch = {
        int(branch["id"]): {
            permission for permission in (
                "sales.read", "inventory.read", "products.read",
                "intelligence.evaluations.read",
            )
            if has_permission(principal, permission, branch_id=int(branch["id"]))
        }
        for branch in allowed
    }
    can_sales = any("sales.read" in values for values in permissions_by_branch.values())
    can_inventory = any("inventory.read" in values for values in permissions_by_branch.values())
    can_products = any("products.read" in values for values in permissions_by_branch.values())
    can_evaluations = any("intelligence.evaluations.read" in values for values in permissions_by_branch.values())

    options = []
    if can_sales:
        options.append("Análisis de ventas")
    if can_inventory:
        options.append("Análisis de inventario")
    if can_products:
        options.append("Análisis de productos")
    if can_sales and len(allowed) > 1:
        options.append("Comparar sucursales")
    if can_evaluations:
        options.append("Historial de pronósticos")
    if not options:
        st.info("Tu rol todavía no tiene permisos de lectura para los análisis de este módulo.")
        return

    with st.container(border=True):
        st.markdown("### Ejecutar un análisis")
        analysis = st.selectbox("¿Qué deseas analizar?", options, key="pri_intelligence_analysis")
        start_default = date.today() - timedelta(days=29)
        end_default = date.today()
        if analysis in {"Análisis de ventas", "Comparar sucursales"}:
            selected_range = st.date_input(
                "Período", value=(start_default, end_default),
                key="pri_intelligence_period", format="DD/MM/YYYY",
            )
            if not isinstance(selected_range, (tuple, list)) or len(selected_range) != 2:
                st.caption("Selecciona una fecha inicial y final para continuar.")
                return
            start, end = selected_range
            if start > end:
                st.error("La fecha inicial no puede ser posterior a la fecha final.")
                return
        else:
            start, end = start_default, end_default
        st.caption("Alcance: " + " · ".join(str(item.get("name") or _branch_label(item)) for item in allowed))
        run = st.button("Ejecutar análisis", type="primary", use_container_width=True, key="pri_intelligence_run")
    if not run:
        st.info("Selecciona un análisis y presiona «Ejecutar análisis» para consultar los datos autorizados de tus sucursales.")
        return

    try:
        branch_ids = [
            int(branch["id"]) for branch in allowed
            if analysis == "Historial de pronósticos"
            or (
                ("Análisis de ventas" in analysis or analysis == "Comparar sucursales")
                and "sales.read" in permissions_by_branch[int(branch["id"])]
            )
            or (analysis == "Análisis de inventario" and "inventory.read" in permissions_by_branch[int(branch["id"])])
            or (analysis == "Análisis de productos" and "products.read" in permissions_by_branch[int(branch["id"])])
        ]
        if analysis == "Análisis de ventas":
            _render_sales_analysis(supabase, branch_ids, start, end)
        elif analysis == "Análisis de inventario":
            product_read_ids = [
                int(branch["id"]) for branch in allowed
                if int(branch["id"]) in branch_ids
                and "products.read" in permissions_by_branch[int(branch["id"])]
            ]
            _render_inventory_analysis(supabase, branch_ids, product_read_ids)
        elif analysis == "Análisis de productos":
            _render_product_analysis(supabase, branch_ids)
        elif analysis == "Comparar sucursales":
            _render_branch_comparison(supabase, [
                branch for branch in allowed if int(branch["id"]) in branch_ids
            ], start, end)
        elif analysis == "Historial de pronósticos":
            from src.forecast_evaluations import render_forecast_evaluations_page
            render_forecast_evaluations_page(supabase, principal, allowed)
    except Exception:
        st.error("No se pudo completar el análisis. PRI no mostrará resultados parciales ni datos fuera de tus permisos.")
