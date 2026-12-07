"""Permission-aware sales and business reports for PRI customer workspaces.

Daily aggregates and individual POS tickets are presented as separate sources
so importing the same business period in both formats cannot silently double
count revenue. Queries use the authenticated Supabase client and PostgreSQL RLS.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
import math
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from src.db_pagination import fetch_all_pages
from src.pri_ai_core.security import has_permission

MAX_REPORT_DAYS = 366
PAGE_SIZE = 1000
TICKET_ID_BATCH_SIZE = 250
PANAMA_TZ = ZoneInfo("America/Panama")

DAILY_SOURCE = "Ventas diarias agregadas"
TICKET_SOURCE = "Tickets individuales (POS)"


def _empty_report_frames() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    return (
        pd.DataFrame(columns=["Fecha", "Ingresos", "Unidades", "Registros"]),
        pd.DataFrame(columns=["Producto", "SKU", "Ingresos", "Unidades", "Registros"]),
        pd.DataFrame(columns=["Sucursal", "Ingresos", "Unidades", "Registros"]),
    )


def _product_labels(products: list[dict[str, Any]]) -> dict[int, tuple[str, str]]:
    return {
        int(item["id"]): (
            str(item.get("name") or f"Producto #{item['id']}"),
            str(item.get("sku") or "—"),
        )
        for item in products
        if isinstance(item, dict) and item.get("id") is not None
    }


def _branch_labels(branches: list[dict[str, Any]]) -> dict[int, str]:
    return {
        int(item["id"]): str(item.get("name") or f"Sucursal #{item['id']}")
        for item in branches
        if isinstance(item, dict) and item.get("id") is not None
    }


def aggregate_report_rows(
    sales_rows: list[dict[str, Any]],
    products: list[dict[str, Any]],
    branches: list[dict[str, Any]],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Build daily, product and branch summaries from daily_sales aggregates."""
    daily, product_summary, branch_summary = _empty_report_frames()
    if not sales_rows:
        return daily, product_summary, branch_summary

    frame = pd.DataFrame(sales_rows)
    required = {
        "sale_date", "quantity_sold", "total_amount", "product_id",
        "supermarket_id",
    }
    if not required.issubset(frame.columns):
        raise ValueError("La consulta de ventas diarias devolvió columnas incompletas.")

    frame["sale_date"] = pd.to_datetime(frame["sale_date"], errors="coerce")
    for field in ("quantity_sold", "total_amount", "product_id", "supermarket_id"):
        frame[field] = pd.to_numeric(frame[field], errors="coerce")
    numeric_fields = ["quantity_sold", "total_amount", "product_id", "supermarket_id"]
    frame = frame.dropna(subset=["sale_date", *numeric_fields])
    frame = frame.loc[
        frame[numeric_fields].apply(lambda column: column.map(math.isfinite)).all(axis=1)
    ]
    if frame.empty:
        return daily, product_summary, branch_summary

    frame["Fecha"] = frame["sale_date"].dt.date.astype(str)
    products_by_id = _product_labels(products)
    branches_by_id = _branch_labels(branches)
    frame["Producto"] = frame["product_id"].astype(int).map(
        lambda value: products_by_id.get(value, (f"Producto #{value}", "—"))[0]
    )
    frame["SKU"] = frame["product_id"].astype(int).map(
        lambda value: products_by_id.get(value, ("", "—"))[1]
    )
    frame["Sucursal"] = frame["supermarket_id"].astype(int).map(
        lambda value: branches_by_id.get(value, f"Sucursal #{value}")
    )

    daily = (
        frame.groupby("Fecha", as_index=False)
        .agg(
            Ingresos=("total_amount", "sum"),
            Unidades=("quantity_sold", "sum"),
            Registros=("product_id", "size"),
        )
        .sort_values("Fecha")
    )
    product_summary = (
        frame.groupby(["product_id", "Producto", "SKU"], as_index=False)
        .agg(
            Ingresos=("total_amount", "sum"),
            Unidades=("quantity_sold", "sum"),
            Registros=("product_id", "size"),
        )
        .sort_values(["Ingresos", "Unidades"], ascending=False)
        [["Producto", "SKU", "Ingresos", "Unidades", "Registros"]]
    )
    branch_summary = (
        frame.groupby(["supermarket_id", "Sucursal"], as_index=False)
        .agg(
            Ingresos=("total_amount", "sum"),
            Unidades=("quantity_sold", "sum"),
            Registros=("product_id", "size"),
        )
        .sort_values("Ingresos", ascending=False)
        [["Sucursal", "Ingresos", "Unidades", "Registros"]]
    )
    return daily, product_summary, branch_summary


def aggregate_ticket_report_rows(
    sales_rows: list[dict[str, Any]],
    item_rows: list[dict[str, Any]],
    products: list[dict[str, Any]],
    branches: list[dict[str, Any]],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Build summaries from POS headers and their individual product lines."""
    daily, product_summary, branch_summary = _empty_report_frames()
    if not sales_rows:
        return daily, product_summary, branch_summary

    sales = pd.DataFrame(sales_rows)
    required_sales = {"id", "sold_at", "total_amount", "supermarket_id"}
    if not required_sales.issubset(sales.columns):
        raise ValueError("La consulta de tickets devolvió columnas incompletas.")
    sales["sold_at"] = pd.to_datetime(sales["sold_at"], errors="coerce", utc=True)
    for field in ("total_amount", "supermarket_id", "id"):
        sales[field] = pd.to_numeric(sales[field], errors="coerce")
    numeric_fields = ["total_amount", "supermarket_id", "id"]
    sales = sales.dropna(subset=["sold_at", *numeric_fields])
    sales = sales.loc[
        sales[numeric_fields].apply(lambda column: column.map(math.isfinite)).all(axis=1)
    ]
    if sales.empty:
        return daily, product_summary, branch_summary

    sales["Fecha"] = (
        sales["sold_at"].dt.tz_convert(PANAMA_TZ).dt.date.astype(str)
    )
    branches_by_id = _branch_labels(branches)
    sales["Sucursal"] = sales["supermarket_id"].astype(int).map(
        lambda value: branches_by_id.get(value, f"Sucursal #{value}")
    )
    daily = (
        sales.groupby("Fecha", as_index=False)
        .agg(
            Ingresos=("total_amount", "sum"),
            Unidades=("id", "size"),
            Registros=("id", "size"),
        )
        .sort_values("Fecha")
    )
    # For ticket data, the daily Unidades field is intentionally replaced
    # below with the sum of actual sold quantities, not ticket count.
    if item_rows:
        items = pd.DataFrame(item_rows)
        required_items = {
            "sale_id", "product_id", "quantity", "unit_price",
            "discount", "supermarket_id",
        }
        if not required_items.issubset(items.columns):
            raise ValueError("La consulta de líneas de tickets devolvió columnas incompletas.")
        for field in ("sale_id", "product_id", "quantity", "unit_price", "discount", "supermarket_id"):
            items[field] = pd.to_numeric(items[field], errors="coerce")
        numeric_fields = ["sale_id", "product_id", "quantity", "unit_price", "discount", "supermarket_id"]
        items = items.dropna(subset=numeric_fields)
        items = items.loc[
            items[numeric_fields].apply(lambda column: column.map(math.isfinite)).all(axis=1)
        ]
        allowed_sales = set(sales["id"].astype(int))
        items = items[items["sale_id"].astype(int).isin(allowed_sales)].copy()
        items["Importe"] = items["quantity"] * items["unit_price"] - items["discount"]
        items = items.loc[items["Importe"].map(math.isfinite)].copy()
        items["Fecha"] = items["sale_id"].astype(int).map(
            sales.set_index(sales["id"].astype(int))["Fecha"].to_dict()
        )
        items["Sucursal"] = items["supermarket_id"].astype(int).map(
            lambda value: branches_by_id.get(value, f"Sucursal #{value}")
        )
        products_by_id = _product_labels(products)
        items["Producto"] = items["product_id"].astype(int).map(
            lambda value: products_by_id.get(value, (f"Producto #{value}", "—"))[0]
        )
        items["SKU"] = items["product_id"].astype(int).map(
            lambda value: products_by_id.get(value, ("", "—"))[1]
        )
        product_summary = (
            items.groupby(["product_id", "Producto", "SKU"], as_index=False)
            .agg(
                Ingresos=("Importe", "sum"),
                Unidades=("quantity", "sum"),
                Registros=("sale_id", "size"),
            )
            .sort_values(["Ingresos", "Unidades"], ascending=False)
            [["Producto", "SKU", "Ingresos", "Unidades", "Registros"]]
        )
        units_by_date = items.groupby("Fecha")["quantity"].sum()
        daily["Unidades"] = daily["Fecha"].map(units_by_date).fillna(0)
    else:
        daily["Unidades"] = 0

    branch_summary = (
        sales.groupby(["supermarket_id", "Sucursal"], as_index=False)
        .agg(
            Ingresos=("total_amount", "sum"),
            Unidades=("id", "size"),
            Registros=("id", "size"),
        )
        .sort_values("Ingresos", ascending=False)
        [["Sucursal", "Ingresos", "Unidades", "Registros"]]
    )
    if item_rows:
        branch_units = items.groupby("Sucursal")["quantity"].sum()
        branch_summary["Unidades"] = branch_summary["Sucursal"].map(branch_units).fillna(0)
    else:
        branch_summary["Unidades"] = 0
    return daily, product_summary, branch_summary


def _load_daily_report_data(
    supabase, branch_ids: list[int], start_date: date, end_date: date
) -> tuple[pd.DataFrame, list[dict], list[dict]]:
    sales_query = (
        supabase.table("daily_sales")
        .select("sale_date, product_id, quantity_sold, total_amount, supermarket_id")
        .in_("supermarket_id", branch_ids)
        .gte("sale_date", start_date.isoformat())
        .lte("sale_date", end_date.isoformat())
        .order("sale_date")
        .order("product_id")
        .order("supermarket_id")
    )
    sales_rows = fetch_all_pages(sales_query, page_size=PAGE_SIZE)
    products = fetch_all_pages(
        supabase.table("products")
        .select("id, supermarket_id, name, sku")
        .in_("supermarket_id", branch_ids)
        .order("id"),
        page_size=PAGE_SIZE,
    )
    return pd.DataFrame(sales_rows), products, sales_rows


def _load_ticket_report_data(
    supabase, branch_ids: list[int], start_date: date, end_date: date
) -> tuple[list[dict], list[dict], list[dict]]:
    start_at = datetime.combine(start_date, time.min, tzinfo=PANAMA_TZ).isoformat()
    end_at = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=PANAMA_TZ).isoformat()
    sales_rows = fetch_all_pages(
        supabase.table("sales")
        .select("id, sold_at, total_amount, supermarket_id")
        .in_("supermarket_id", branch_ids)
        .gte("sold_at", start_at)
        .lt("sold_at", end_at)
        .order("sold_at")
        .order("id"),
        page_size=PAGE_SIZE,
    )
    sale_ids = [int(row["id"]) for row in sales_rows if row.get("id") is not None]
    item_rows: list[dict] = []
    for offset in range(0, len(sale_ids), TICKET_ID_BATCH_SIZE):
        batch_ids = sale_ids[offset:offset + TICKET_ID_BATCH_SIZE]
        item_rows.extend(fetch_all_pages(
            supabase.table("sale_items")
            .select("sale_id, product_id, quantity, unit_price, discount, supermarket_id")
            .in_("supermarket_id", branch_ids)
            .in_("sale_id", batch_ids)
            .order("sale_id")
            .order("id"),
            page_size=PAGE_SIZE,
        ))
    products = fetch_all_pages(
        supabase.table("products")
        .select("id, supermarket_id, name, sku")
        .in_("supermarket_id", branch_ids)
        .order("id"),
        page_size=PAGE_SIZE,
    )
    return sales_rows, item_rows, products


def _required_permissions_for_page(page: str) -> tuple[str, ...]:
    """Return the least-privilege permission set for each sales workspace page."""
    if page == "sales":
        return ("sales.read",)
    if page == "reports":
        return ("sales.read", "reports.read")
    raise ValueError(f"Página de ventas no reconocida: {page}")


def _authorized_branches(
    principal: dict,
    selected_branches: list[dict[str, Any]],
    *,
    page: str,
) -> list[dict[str, Any]]:
    required_permissions = _required_permissions_for_page(page)
    readable: list[dict[str, Any]] = []
    for branch in selected_branches:
        if not isinstance(branch, dict) or branch.get("id") is None:
            continue
        branch_id = int(branch["id"])
        if all(
            has_permission(principal, permission, branch_id=branch_id)
            for permission in required_permissions
        ):
            readable.append(branch)
    return readable


def _report_period(key: str) -> tuple[date, date] | None:
    today = date.today()
    selected = st.date_input(
        "Período del reporte",
        value=(today - timedelta(days=29), today),
        key=key,
        format="DD/MM/YYYY",
    )
    if not isinstance(selected, (tuple, list)) or len(selected) != 2:
        st.info("Selecciona una fecha inicial y una fecha final.")
        return None
    start_date, end_date = selected
    if start_date > end_date:
        st.error("La fecha inicial no puede ser posterior a la fecha final.")
        return None
    if (end_date - start_date).days + 1 > MAX_REPORT_DAYS:
        st.error(f"El período máximo permitido es de {MAX_REPORT_DAYS} días.")
        return None
    return start_date, end_date


def _load_and_aggregate(
    supabase,
    branch_ids: list[int],
    branches: list[dict[str, Any]],
    start_date: date,
    end_date: date,
    source: str,
):
    if source == DAILY_SOURCE:
        _, products, sales_rows = _load_daily_report_data(
            supabase, branch_ids, start_date, end_date
        )
        return aggregate_report_rows(sales_rows, products, branches)
    sales_rows, item_rows, products = _load_ticket_report_data(
        supabase, branch_ids, start_date, end_date
    )
    return aggregate_ticket_report_rows(sales_rows, item_rows, products, branches)


def _render_source_and_data(
    supabase,
    principal: dict,
    selected_branches: list[dict[str, Any]],
    *,
    page: str,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, date, date, str] | None:
    readable = _authorized_branches(principal, selected_branches, page=page)
    if not readable:
        required = _required_permissions_for_page(page)
        permission_labels = " y ".join(required)
        st.info(
            f"Necesitas el permiso {permission_labels} en una sucursal "
            "para consultar esta información."
        )
        return None
    period = _report_period(f"pri_{page}_report_dates")
    if period is None:
        return None
    start_date, end_date = period
    source = st.selectbox(
        "Fuente de ventas",
        [DAILY_SOURCE, TICKET_SOURCE],
        key=f"pri_{page}_sales_source",
        help="Mantén las fuentes separadas para evitar sumar dos veces un mismo período importado en formatos distintos.",
    )
    try:
        daily, product_summary, branch_summary = _load_and_aggregate(
            supabase,
            [int(branch["id"]) for branch in readable],
            readable,
            start_date,
            end_date,
            source,
        )
    except Exception:
        st.error("No se pudieron cargar los datos de ventas del período y fuente seleccionados.")
        return None
    if daily.empty:
        st.info(
            "No hay registros para esta fuente, período y sucursales. "
            "Los reportes no inventan ni mezclan datos de otras fuentes."
        )
        return None
    return daily, product_summary, branch_summary, start_date, end_date, source


def render_sales_page(
    supabase, principal: dict, selected_branches: list[dict[str, Any]]
) -> None:
    """Render sales overview with an explicit choice of source dataset."""
    st.subheader("Rendimiento de ventas")
    result = _render_source_and_data(
        supabase, principal, selected_branches, page="sales"
    )
    if result is None:
        return
    daily, product_summary, branch_summary, start_date, end_date, source = result
    revenue = float(daily["Ingresos"].sum())
    units = float(daily["Unidades"].sum())
    kpis = st.columns(3)
    kpis[0].metric("Ingresos del período", f"$ {revenue:,.2f}")
    kpis[1].metric("Unidades vendidas", f"{units:,.2f}")
    kpis[2].metric("Registros", f"{int(daily['Registros'].sum()):,}")
    st.caption(f"Fuente: {source}")
    st.line_chart(daily.set_index("Fecha")[["Ingresos"]], use_container_width=True)
    st.dataframe(daily, use_container_width=True, hide_index=True)
    st.download_button(
        "Descargar ventas (CSV)",
        data=daily.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"pri_ventas_{start_date}_{end_date}.csv",
        mime="text/csv",
        use_container_width=True,
    )


def render_reports_page(
    supabase, principal: dict, selected_branches: list[dict[str, Any]]
) -> None:
    """Render extended reports without mixing distinct sales data sources."""
    st.subheader("Reportes empresariales")
    result = _render_source_and_data(
        supabase, principal, selected_branches, page="reports"
    )
    if result is None:
        return
    daily, product_summary, branch_summary, start_date, end_date, source = result
    revenue = float(daily["Ingresos"].sum())
    units = float(daily["Unidades"].sum())
    kpis = st.columns(4)
    kpis[0].metric("Ingresos del período", f"$ {revenue:,.2f}")
    kpis[1].metric("Unidades vendidas", f"{units:,.2f}")
    kpis[2].metric("Productos vendidos", f"{len(product_summary):,}")
    kpis[3].metric("Registros", f"{int(daily['Registros'].sum()):,}")
    st.caption(f"Fuente: {source}")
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
    st.dataframe(
        product_summary.sort_values(["Unidades", "Ingresos"], ascending=False).head(10),
        use_container_width=True,
        hide_index=True,
    )
    st.download_button(
        "Descargar resumen diario (CSV)",
        data=daily.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"pri_reporte_diario_{start_date}_{end_date}.csv",
        mime="text/csv",
        use_container_width=True,
    )
    st.download_button(
        "Descargar ranking de productos (CSV)",
        data=product_summary.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"pri_ranking_productos_{start_date}_{end_date}.csv",
        mime="text/csv",
        use_container_width=True,
    )
    st.caption(
        "Los reportes se limitan a las sucursales autorizadas y al período seleccionado. "
        "Las ventas diarias agregadas y los tickets POS se consultan por separado."
    )
