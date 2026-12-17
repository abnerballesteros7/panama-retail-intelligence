"""Commercial preview dashboard for PRI using clearly labeled synthetic data.

This module is intentionally isolated from Supabase. It must never be used
as a source of customer or production business data.
"""
from __future__ import annotations

from pathlib import Path
import html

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


def _metric_card(label: str, value: str, detail: str) -> str:
    """Return a compact, presentation-ready KPI card."""
    return f"""
    <div class="pri-kpi-card">
        <div class="pri-kpi-label">{html.escape(str(label))}</div>
        <div class="pri-kpi-value">{html.escape(str(value))}</div>
        <div class="pri-kpi-detail">{html.escape(str(detail))}</div>
    </div>
    """


def _apply_visual_theme() -> None:
    """Apply a cohesive visual layer without changing Streamlit configuration."""
    st.markdown(
        """
        <style>
        :root {
            --pri-bg: #0b1420;
            --pri-surface: #132235;
            --pri-surface-2: #182b40;
            --pri-border: rgba(160, 185, 207, .14);
            --pri-text: #edf4fa;
            --pri-muted: #9db0c2;
            --pri-accent: #45cdbb;
            --pri-accent-soft: rgba(69, 205, 187, .12);
        }
        .stApp { background: var(--pri-bg); }
        [data-testid="stHeader"] { background: rgba(11, 20, 32, .88); }
        [data-testid="stSidebar"] {
            background: #0e1b2a;
            border-right: 1px solid var(--pri-border);
        }
        [data-testid="stSidebar"] > div { background: transparent; }
        .main .block-container,
        [data-testid="stMainBlockContainer"] {
            width: 100% !important;
            max-width: none !important;
            margin-left: 0 !important;
            margin-right: 0 !important;
            box-sizing: border-box !important;
        }
        .main .block-container {
            padding: 2.2rem clamp(1rem, 2vw, 1.65rem) 3rem !important;
        }
        h1, h2, h3 { letter-spacing: -.035em; }
        h2 { font-size: 1.35rem !important; font-weight: 700 !important; }
        [data-testid="stCaptionContainer"] p { color: var(--pri-muted); }
        [data-testid="stAlert"] {
            border: 1px solid rgba(244, 190, 86, .28);
            border-radius: 12px;
        }
        [data-testid="stDateInput"] label { color: var(--pri-muted); font-weight: 600; }
        [data-testid="stDateInput"] input {
            background: var(--pri-surface);
            border-color: var(--pri-border);
            border-radius: 10px;
        }
        [data-testid="stButton"] button, [data-testid="stDownloadButton"] button {
            border-radius: 10px;
            border: 1px solid var(--pri-border);
            font-weight: 650;
        }
        [data-testid="stButton"] button:hover, [data-testid="stDownloadButton"] button:hover {
            border-color: var(--pri-accent);
            color: var(--pri-accent);
        }
        [data-testid="stDataFrame"] {
            border: 1px solid var(--pri-border);
            border-radius: 12px;
            overflow: hidden;
        }
        .pri-eyebrow {
            color: var(--pri-accent);
            font-size: .72rem;
            font-weight: 850;
            letter-spacing: .19em;
            text-transform: uppercase;
            margin-bottom: .55rem;
        }
        .pri-title {
            color: var(--pri-text);
            font-size: clamp(2rem, 3vw, 2.65rem);
            font-weight: 820;
            line-height: 1.08;
            letter-spacing: -.055em;
            margin: 0;
        }
        .pri-subtitle {
            color: var(--pri-muted);
            font-size: .98rem;
            margin-top: .7rem;
            margin-bottom: 1.25rem;
        }
        .pri-demo-strip {
            display: flex;
            align-items: center;
            gap: .65rem;
            background: rgba(244, 190, 86, .09);
            border: 1px solid rgba(244, 190, 86, .24);
            border-radius: 11px;
            color: #f3d69b;
            padding: .7rem .95rem;
            font-size: .82rem;
            margin: .2rem 0 1.25rem 0;
        }
        .pri-demo-dot {
            width: 8px; height: 8px; min-width: 8px;
            border-radius: 50%; background: #e9b957;
        }
        .pri-kpi-card {
            min-height: 126px;
            padding: 1.05rem 1.1rem .95rem;
            border-radius: 14px;
            background: linear-gradient(145deg, #172a3e, #112033);
            border: 1px solid var(--pri-border);
            box-shadow: 0 8px 24px rgba(0,0,0,.12);
        }
        .pri-kpi-label {
            color: var(--pri-muted);
            font-size: .75rem;
            font-weight: 700;
            letter-spacing: .07em;
            text-transform: uppercase;
        }
        .pri-kpi-value {
            color: var(--pri-text);
            font-size: clamp(1.45rem, 2vw, 2rem);
            font-weight: 780;
            letter-spacing: -.045em;
            margin-top: .48rem;
            line-height: 1.15;
            white-space: nowrap;
        }
        .pri-kpi-detail {
            color: var(--pri-accent);
            font-size: .73rem;
            margin-top: .5rem;
        }
        .pri-section-heading {
            color: var(--pri-text);
            font-size: 1.15rem;
            font-weight: 750;
            letter-spacing: -.025em;
            margin: .4rem 0 .15rem;
        }
        .pri-section-note {
            color: var(--pri-muted);
            font-size: .8rem;
            margin-bottom: .65rem;
        }
        [data-testid="stVerticalBlockBorderWrapper"] {
            background: var(--pri-surface);
            border: 1px solid var(--pri-border);
            border-radius: 14px;
            padding: .9rem 1rem .6rem;
        }
        [data-testid="stVegaLiteChart"] {
            background: transparent;
        }
        .pri-footer {
            border-top: 1px solid var(--pri-border);
            color: var(--pri-muted);
            font-size: .75rem;
            margin-top: 1.5rem;
            padding-top: 1rem;
        }
        @media (max-width: 760px) {
            .block-container { padding: 1.2rem 1rem 2rem; }
            .pri-kpi-card { min-height: 112px; padding: .85rem; }
            .pri-kpi-value { font-size: 1.35rem; }
            .pri-demo-strip { align-items: flex-start; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def show_commercial_demo(*, public_mode: bool = False) -> None:
    """Render a read-only commercial preview using local synthetic data only."""
    _apply_visual_theme()

    if public_mode:
        st.sidebar.caption("PRI · DEMO CENTER")
        st.sidebar.info("Entorno público de demostración. No introduzcas información confidencial.")
        if st.sidebar.button(
            "← Volver al acceso PRI",
            key="pri_public_demo_back",
            use_container_width=True,
        ):
            st.query_params.clear()
            st.rerun()
    else:
        st.sidebar.caption("PRI · VISTA PREVIA COMERCIAL")
        if st.sidebar.button(
            "← Volver al Centro de Control",
            key="pri_demo_back_to_control",
            use_container_width=True,
        ):
            st.session_state["pri_commercial_demo_open"] = False
            st.rerun()

    st.markdown(
        """
        <div class="pri-eyebrow">PRI / BUSINESS INTELLIGENCE</div>
        <div class="pri-title">PRI Demo Center</div>
        <div class="pri-subtitle">
            Explora cómo PRI convierte información operativa en indicadores para tomar decisiones.
        </div>
        <div class="pri-demo-strip">
            <span class="pri-demo-dot"></span>
            <span><strong>MODO DEMOSTRACIÓN</strong> · Datos sintéticos de ejemplo.
            No representan a ningún cliente ni operación real de PRI.</span>
        </div>
        """,
        unsafe_allow_html=True,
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

    filtered = data[data["fecha"].dt.date.between(start_date, end_date)].copy()
    if filtered.empty:
        st.info("No hay registros en el período seleccionado.")
        return

    revenue = float(filtered["ingreso_total"].sum())
    units = float(filtered["cantidad"].sum())
    products = int(filtered["producto"].nunique())
    departments_count = int(filtered["departamento"].nunique())
    records = len(filtered)

    st.caption(
        f"{start_date:%d/%m/%Y} — {end_date:%d/%m/%Y}  ·  "
        f"{records:,} registros de producto/día"
    )

    kpis = st.columns(4, gap="medium")
    values = [
        ("INGRESOS SIMULADOS", _money(revenue), "Acumulado del período"),
        ("UNIDADES VENDIDAS", f"{units:,.0f}", "Volumen registrado"),
        ("PRODUCTOS", f"{products:,}", "Productos en el período"),
        ("DEPARTAMENTOS", f"{departments_count:,}", "Categorías representadas"),
    ]
    for column, (label, value, detail) in zip(kpis, values):
        with column:
            st.markdown(_metric_card(label, value, detail), unsafe_allow_html=True)

    st.markdown("<div style='height:1.1rem'></div>", unsafe_allow_html=True)

    daily = (
        filtered.groupby(filtered["fecha"].dt.date)["ingreso_total"]
        .sum()
        .rename("Ingresos")
        .to_frame()
    )
    daily.index.name = "Fecha"

    with st.container(border=True):
        st.markdown(
            '<div class="pri-section-heading">Evolución de ingresos</div>'
            '<div class="pri-section-note">Comportamiento diario durante el período seleccionado</div>',
            unsafe_allow_html=True,
        )
        st.line_chart(
            daily,
            y="Ingresos",
            use_container_width=True,
            color="#45cdbb",
        )

    left, right = st.columns([1, 1], gap="large")
    with left:
        departments = (
            filtered.groupby("departamento")["ingreso_total"]
            .sum()
            .sort_values(ascending=False)
            .rename("Ingresos")
            .to_frame()
        )
        with st.container(border=True):
            st.markdown(
                '<div class="pri-section-heading">Ingresos por departamento</div>'
                '<div class="pri-section-note">Distribución de ingresos por categoría</div>',
                unsafe_allow_html=True,
            )
            st.bar_chart(
                departments,
                y="Ingresos",
                use_container_width=True,
                color="#45cdbb",
            )

    with right:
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
        with st.container(border=True):
            st.markdown(
                '<div class="pri-section-heading">Productos destacados</div>'
                '<div class="pri-section-note">Los 10 productos con mayores ingresos</div>',
                unsafe_allow_html=True,
            )
            st.dataframe(
                top_products,
                use_container_width=True,
                hide_index=True,
                height=355,
            )

    monthly = (
        filtered.assign(mes=filtered["fecha"].dt.to_period("M").astype(str))
        .groupby("mes")["ingreso_total"]
        .sum()
        .rename("Ingresos")
        .to_frame()
    )
    monthly.index.name = "Mes"

    with st.container(border=True):
        st.markdown(
            '<div class="pri-section-heading">Resumen mensual</div>'
            '<div class="pri-section-note">Comparación de ingresos entre meses</div>',
            unsafe_allow_html=True,
        )
        st.bar_chart(
            monthly,
            y="Ingresos",
            use_container_width=True,
            color="#45cdbb",
        )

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

    st.markdown(
        '<div class="pri-footer">PRI · Panama Retail Intelligence · '
        'Vista de demostración de solo lectura. Fuente: datos sintéticos '
        'incluidos en el repositorio. No consulta ni modifica Supabase.</div>',
        unsafe_allow_html=True,
    )
