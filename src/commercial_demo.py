"""Commercial preview dashboard for PRI using clearly labeled synthetic data.

This module is intentionally isolated from Supabase. It must never be used
as a source of customer or production business data.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st


REQUIRED_COLUMNS = {
    "fecha",
    "producto",
    "departamento",
    "cantidad",
    "ingreso_total",
}


class DemoDataError(ValueError):
    """Raised when the synthetic demo dataset is missing or malformed."""


def normalize_demo_data(data: pd.DataFrame) -> pd.DataFrame:
    """Validate and normalize the synthetic sales dataset."""
    if not isinstance(data, pd.DataFrame):
        raise DemoDataError("El archivo de demostración no contiene una tabla válida.")

    missing = REQUIRED_COLUMNS - set(data.columns)
    if missing:
        raise DemoDataError(
            "Faltan columnas requeridas en los datos de demostración: "
            + ", ".join(sorted(missing))
        )

    result = data[list(sorted(REQUIRED_COLUMNS))].copy()
    result["fecha"] = pd.to_datetime(result["fecha"], errors="coerce")
    result["cantidad"] = pd.to_numeric(result["cantidad"], errors="coerce")
    result["ingreso_total"] = pd.to_numeric(
        result["ingreso_total"], errors="coerce"
    )

    if result.empty:
        raise DemoDataError("El archivo de demostración está vacío.")
    if result[["fecha", "cantidad", "ingreso_total"]].isna().any().any():
        raise DemoDataError(
            "Los datos de demostración contienen fechas o valores numéricos inválidos."
        )
    if (result["cantidad"] < 0).any() or (result["ingreso_total"] < 0).any():
        raise DemoDataError("Los datos de demostración contienen valores negativos.")
    if result["producto"].isna().any() or result["departamento"].isna().any():
        raise DemoDataError("Hay productos o departamentos sin identificar.")

    result["producto"] = result["producto"].astype(str).str.strip()
    result["departamento"] = result["departamento"].astype(str).str.strip()
    if (result["producto"] == "").any() or (result["departamento"] == "").any():
        raise DemoDataError("Hay productos o departamentos sin identificar.")

    return result.sort_values("fecha").reset_index(drop=True)


@st.cache_data(show_spinner=False)
def load_demo_sales() -> pd.DataFrame:
    """Load the repository's synthetic dataset; never query customer tables."""
    data_path = (
        Path(__file__).resolve().parents[1]
        / "data"
        / "processed"
        / "historial_ventas.csv"
    )
    if not data_path.is_file():
        raise DemoDataError(
            "No se encontró data/processed/historial_ventas.csv."
        )

    try:
        source = pd.read_csv(data_path)
    except Exception as exc:
        raise DemoDataError(
            "No se pudo leer el archivo de demostración."
        ) from exc

    return normalize_demo_data(source)


def _money(value: float) -> str:
    return f"$ {value:,.2f}"


def show_commercial_demo() -> None:
    """Render a read-only commercial preview for the platform Super Admin."""
    st.markdown(
        """
        <div style="color:#45CDBB;font-size:11px;font-weight:800;
        letter-spacing:2px;text-transform:uppercase;margin-bottom:8px;">
            PRI / BUSINESS INTELLIGENCE
        </div>
        <div style="font-size:31px;font-weight:800;letter-spacing:-.7px;
        line-height:1.2;">Dashboard ejecutivo</div>
        <div style="color:#91A5B9;font-size:14px;line-height:1.65;
        margin-top:8px;margin-bottom:18px;">
            Vista previa comercial del análisis de ventas, productos y departamentos.
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.sidebar.caption("VISTA PREVIA COMERCIAL")
    if st.sidebar.button(
        "← Volver al Centro de Control",
        key="pri_demo_back_to_control",
        use_container_width=True,
    ):
        st.session_state["pri_commercial_demo_open"] = False
        st.rerun()

    st.warning(
        "MODO DEMOSTRACIÓN · Todos los indicadores de esta pantalla provienen "
        "de datos sintéticos. No representan ventas, resultados ni información "
        "de Super Carnes ni de ningún cliente de PRI."
    )

    try:
        data = load_demo_sales()
    except DemoDataError as error:
        st.error(str(error))
        return

    min_date = data["fecha"].min().date()
    max_date = data["fecha"].max().date()

    selected_range = st.date_input(
        "Período de análisis",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
        format="DD/MM/YYYY",
        key="pri_demo_date_range",
    )
    if isinstance(selected_range, (tuple, list)) and len(selected_range) == 2:
        start_date, end_date = selected_range
    elif isinstance(selected_range, (tuple, list)) and len(selected_range) == 1:
        start_date = end_date = selected_range[0]
    else:
        st.info("Selecciona una fecha inicial y final para consultar el período.")
        return

    filtered = data[
        data["fecha"].dt.date.between(start_date, end_date)
    ].copy()

    if filtered.empty:
        st.info("No hay registros en el período seleccionado.")
        return

    revenue = float(filtered["ingreso_total"].sum())
    units = float(filtered["cantidad"].sum())
    products = int(filtered["producto"].nunique())
    departments_count = int(filtered["departamento"].nunique())
    records = len(filtered)

    st.caption(
        f"Período: {start_date:%d/%m/%Y} — {end_date:%d/%m/%Y} "
        f"· {records:,} registros de producto/día"
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Ingresos simulados", _money(revenue))
    k2.metric("Unidades vendidas", f"{units:,.0f}")
    k3.metric("Productos", f"{products:,}")
    k4.metric("Departamentos", f"{departments_count:,}")

    st.divider()
    st.subheader("Evolución de ingresos")
    daily = (
        filtered.groupby(filtered["fecha"].dt.date)["ingreso_total"]
        .sum()
        .rename("Ingresos")
        .to_frame()
    )
    daily.index.name = "Fecha"
    st.line_chart(daily, y="Ingresos", use_container_width=True)

    left, right = st.columns(2)
    with left:
        st.subheader("Ingresos por departamento")
        departments = (
            filtered.groupby("departamento", as_index=True)["ingreso_total"]
            .sum()
            .sort_values(ascending=False)
            .rename("Ingresos")
            .to_frame()
        )
        st.bar_chart(departments, y="Ingresos", use_container_width=True)

    with right:
        st.subheader("Productos destacados")
        top_products = (
            filtered.groupby("producto")
            .agg(
                Unidades=("cantidad", "sum"),
                Ingresos=("ingreso_total", "sum"),
            )
            .sort_values("Ingresos", ascending=False)
            .head(10)
            .reset_index()
            .rename(columns={"producto": "Producto"})
        )
        top_products["Ingresos"] = top_products["Ingresos"].map(_money)
        st.dataframe(
            top_products,
            use_container_width=True,
            hide_index=True,
        )

    st.divider()
    st.subheader("Resumen mensual")
    monthly = (
        filtered.assign(mes=filtered["fecha"].dt.to_period("M").astype(str))
        .groupby("mes")["ingreso_total"]
        .sum()
        .rename("Ingresos")
        .to_frame()
    )
    monthly.index.name = "Mes"
    st.bar_chart(monthly, y="Ingresos", use_container_width=True)

    export = (
        filtered.groupby(["fecha", "producto", "departamento"], as_index=False)
        .agg(
            cantidad=("cantidad", "sum"),
            ingreso_total=("ingreso_total", "sum"),
        )
        .to_csv(index=False)
        .encode("utf-8-sig")
    )
    st.download_button(
        "Descargar resumen del período (CSV)",
        data=export,
        file_name="pri_demo_resumen_ventas.csv",
        mime="text/csv",
        key="pri_demo_download_csv",
    )

    st.caption(
        "Fuente: conjunto de datos sintéticos incluido en el repositorio PRI. "
        "Esta vista es de solo lectura y no consulta ni modifica Supabase."
    )
