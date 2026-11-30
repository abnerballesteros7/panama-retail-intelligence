"""Permission-aware business reports for PRI customer workspaces.

Reports use daily_sales as the normalized analytical source. All queries run
through the authenticated Supabase client and remain subject to PostgreSQL RLS.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd
import streamlit as st

from src.db_pagination import fetch_all_pages
from src.pri_ai_core.security import has_permission

MAX_REPORT_DAYS = 366
PAGE_SIZE = 1000


def aggregate_report_rows(sales_rows: list[dict[str, Any]], products: list[dict[str, Any]], branches: list[dict[str, Any]]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Build daily, product and branch summaries from authorized daily sales."""
    daily_columns = ["Fecha", "Ingresos", "Unidades", "Registros"]
    product_columns = ["Producto", "SKU", "Ingresos", "Unidades", "Registros"]
    branch_columns = ["Sucursal", "Ingresos", "Unidades", "Registros"]
    if not sales_rows:
        return (pd.DataFrame(columns=daily_columns), pd.DataFrame(columns=product_columns), pd.DataFrame(columns=branch_columns))
    frame = pd.DataFrame(sales_rows)
    required = {"sale_date", "quantity_sold", "total_amount", "product_id", "supermarket_id"}
    if not required.issubset(frame.columns):
        raise ValueError("La consulta de ventas devolvió columnas incompletas.")
    frame["sale_date"] = pd.to_datetime(frame["sale_date"], errors="coerce")
    for field in ("quantity_sold", "total_amount", "product_id", "supermarket_id"):
        frame[field] = pd.to_numeric(frame[field], errors="coerce")
    frame = frame.dropna(subset=["sale_date", "quantity_sold", "total_amount", "product_id", "supermarket_id"])
    if frame.empty:
        return (pd.DataFrame(columns=daily_columns), pd.DataFrame(columns=product_columns), pd.DataFrame(columns=branch_columns))
    frame["Fecha"] = frame["sale_date"].dt.date.astype(str)
    product_map = {int(p["id"]): (str(p.get("name") or f"Producto #{p['id']}"), str(p.get("sku") or "—")) for p in products if p.get("id") is not None}
    branch_map = {int(b["id"]): str(b.get("name") or f"Sucursal #{b['id']}") for b in branches if b.get("id") is not None}
    frame["Producto"] = frame["product_id"].astype(int).map(lambda value: product_map.get(value, (f"Producto #{value}", "—"))[0])
    frame["SKU"] = frame["product_id"].astype(int).map(lambda value: product_map.get(value, ("", "—"))[1])
    frame["Sucursal"] = frame["supermarket_id"].astype(int).map(lambda value: branch_map.get(value, f"Sucursal #{value}"))
    daily = frame.groupby("Fecha", as_index=False).agg(Ingresos=("total_amount", "sum"), Unidades=("quantity_sold", "sum"), Registros=("product_id", "size")).sort_values("Fecha")
    product_summary = frame.groupby(["product_id", "Producto", "SKU"], as_index=False).agg(Ingresos=("total_amount", "sum"), Unidades=("quantity_sold", "sum"), Registros=("product_id", "size")).sort_values(["Ingresos", "Unidades"], ascending=False)[["Producto", "SKU", "Ingresos", "Unidades", "Registros"]]
    branch_summary = frame.groupby(["supermarket_id", "Sucursal"], as_index=False).agg(Ingresos=("total_amount", "sum"), Unidades=("quantity_sold", "sum"), Registros=("product_id", "size")).sort_values("Ingresos", ascending=False)[["Sucursal", "Ingresos", "Unidades", "Registros"]]
    return daily[daily_columns], product_summary[product_columns], branch_summary[branch_columns]


def _load_report_data(supabase, branch_ids: list[int], start_date: date, end_date: date) -> tuple[list[dict], list[dict]]:
    """Load every authorized daily-sales and product row in bounded pages."""
    sales_query = (supabase.table("daily_sales").select("sale_date, product_id, quantity_sold, total_amount, supermarket_id").in_("supermarket_id", branch_ids).gte("sale_date", start_date.isoformat()).lte("sale_date", end_date.isoformat()).order("sale_date").order("product_id").order("supermarket_id"))
    sales_rows = fetch_all_pages(sales_query, page_size=PAGE_SIZE)
    product_rows = fetch_all_pages(supabase.table("products").select("id, supermarket_id, name, sku").in_("supermarket_id", branch_ids).order("id"), page_size=PAGE_SIZE)
    return sales_rows, product_rows


def render_reports_page(supabase, principal: dict, selected_branches: list[dict[str, Any]]) -> None:
    """Render sales reports within the user's explicit branch permissions."""
    st.subheader("Reportes empresariales")
    readable = [b for b in selected_branches if isinstance(b, dict) and b.get("id") is not None and has_permission(principal, "reports.read", branch_id=int(b["id"])) and has_permission(principal, "sales.read", branch_id=int(b["id"]))]
    if not readable:
        st.info("Necesitas los permisos reports.read y sales.read en una sucursal para consultar reportes.")
        return
    today = date.today()
    selected_range = st.date_input("Período del reporte", value=(today - timedelta(days=29), today), key="pri_business_report_dates", format="DD/MM/YYYY")
    if not isinstance(selected_range, (tuple, list)) or len(selected_range) != 2:
        st.info("Selecciona una fecha inicial y una fecha final.")
        return
    start_date, end_date = selected_range
    if start_date > end_date:
        st.error("La fecha inicial no puede ser posterior a la fecha final.")
        return
    if (end_date - start_date).days + 1 > MAX_REPORT_DAYS:
        st.error(f"El período máximo permitido es de {MAX_REPORT_DAYS} días.")
        return
    try:
        sales_rows, products = _load_report_data(supabase, [int(b["id"]) for b in readable], start_date, end_date)
    except Exception:
        st.error("No se pudieron cargar los reportes del período seleccionado.")
        return
    daily, product_summary, branch_summary = aggregate_report_rows(sales_rows, products, readable)
    if daily.empty:
        st.info("No hay ventas diarias registradas para este período y estas sucursales. Cuando existan datos en daily_sales, PRI generará los indicadores aquí.")
        return
    revenue, units = float(daily["Ingresos"].sum()), float(daily["Unidades"].sum())
    kpis = st.columns(4)
    kpis[0].metric("Ingresos del período", f"$ {revenue:,.2f}")
    kpis[1].metric("Unidades vendidas", f"{units:,.0f}")
    kpis[2].metric("Productos vendidos", f"{len(product_summary):,}")
    kpis[3].metric("Registros diarios", f"{int(daily['Registros'].sum()):,}")
    st.divider()
    st.subheader("Tendencia de ingresos")
    st.line_chart(daily.set_index("Fecha")[["Ingresos"]], use_container_width=True)
    st.dataframe(daily, use_container_width=True, hide_index=True)
    left, right = st.columns(2)
    with left:
        st.subheader("Productos con mayores ingresos")
        st.dataframe(product_summary.head(10), use_container_width=True, hide_index=True)
    with right:
        st.subheader("Rendimiento por sucursal")
        st.dataframe(branch_summary, use_container_width=True, hide_index=True)
    st.subheader("Productos más vendidos por unidades")
    st.dataframe(product_summary.sort_values(["Unidades", "Ingresos"], ascending=False).head(10), use_container_width=True, hide_index=True)
    st.download_button("Descargar resumen diario (CSV)", data=daily.to_csv(index=False).encode("utf-8-sig"), file_name=f"pri_reporte_diario_{start_date}_{end_date}.csv", mime="text/csv", use_container_width=True)
    st.download_button("Descargar ranking de productos (CSV)", data=product_summary.to_csv(index=False).encode("utf-8-sig"), file_name=f"pri_ranking_productos_{start_date}_{end_date}.csv", mime="text/csv", use_container_width=True)
    st.caption("Los reportes utilizan ventas diarias agregadas por producto. Los resultados se limitan a las sucursales autorizadas y al período seleccionado.")
