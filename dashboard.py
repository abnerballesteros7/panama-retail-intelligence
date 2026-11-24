
import streamlit as st
import pandas as pd

from src.history import agregar_ventas, cargar_historial

from src.login_view import show_login
from src.auth import logout

from src.super_admin import show_super_admin


# ==========================================
# CONFIGURACIÓN
# ==========================================

st.set_page_config(
    page_title="PRI | Panama Retail Intelligence",
    page_icon="📊",
    layout="wide"
)

# ==========================================
# AUTENTICACIÓN Y CONTROL DE ACCESO
# ==========================================

if "profile" not in st.session_state:
    show_login()
    st.stop()

profile = st.session_state["profile"]

if profile["role"] == "super_admin":
    show_super_admin()
    st.stop()

st.sidebar.success(
    f"Sesión: {profile['full_name'] or 'Usuario'}"
)
st.sidebar.caption(f"Rol: {profile['role']}")

if st.sidebar.button("Cerrar sesión"):
    logout()
    st.rerun()


# ==========================================
# CARGA DE DATOS
# ==========================================

@st.cache_data
def cargar_datos():
    return pd.read_csv("data/raw/ventas.csv")


def validar_datos(df):
    columnas = [
        "fecha",
        "producto",
        "departamento",
        "cantidad",
        "ingreso_total"
    ]

    faltantes = [c for c in columnas if c not in df.columns]

    if faltantes:
        st.error("Faltan columnas obligatorias: " + ", ".join(faltantes))
        st.stop()

    df = df[columnas].copy()

    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")
    df["cantidad"] = pd.to_numeric(df["cantidad"], errors="coerce")
    df["ingreso_total"] = pd.to_numeric(
        df["ingreso_total"], errors="coerce"
    )

    df = df.dropna(subset=columnas)

    return df


# ==========================================
# ENCABEZADO
# ==========================================

st.title("📊 Panama Retail Intelligence")
st.subheader("Sistema inteligente de análisis para supermercados")

st.info("Datos sintéticos de demostración. No representan ventas reales.")


# ==========================================
# CARGA DE ARCHIVOS E HISTORIAL
# ==========================================

st.divider()
st.header("📂 Carga de datos")

archivo = st.file_uploader(
    "Sube el archivo de ventas del supermercado",
    type=["csv"]
)

if archivo is not None:

    try:
        nuevas_ventas = pd.read_csv(archivo)
        st.success("Archivo cargado correctamente.")

        if st.button("Agregar ventas al historial"):

            nuevas_ventas = validar_datos(nuevas_ventas)

            df = agregar_ventas(nuevas_ventas)

            st.success(
                f"Historial actualizado: {len(df):,} registros."
            )

        else:
            df = validar_datos(nuevas_ventas)

    except Exception as e:
        st.error(f"Error al procesar el archivo: {e}")
        st.stop()

else:

    historial = cargar_historial()

    if not historial.empty:
        df = historial.copy()
        st.caption("Mostrando historial acumulado.")

    else:
        df = cargar_datos()
        st.caption("Mostrando datos de demostración.")


# ==========================================
# PREPARACIÓN DE DATOS
# ==========================================

df = validar_datos(df)

if df.empty:
    st.warning("No hay registros válidos para analizar.")
    st.stop()

df_completo = df.copy()


# ==========================================
# FILTRO POR PERÍODO
# ==========================================

st.divider()
st.header("📅 Análisis por período")

periodo = st.selectbox(
    "Selecciona el período de análisis",
    [
        "Último día con ventas",
        "Últimos 7 días",
        "Últimos 30 días",
        "Últimos 90 días",
        "Todo el historial"
    ]
)

fecha_maxima = df["fecha"].max().normalize()

if periodo == "Último día con ventas":

    df = df[df["fecha"].dt.normalize() == fecha_maxima]

elif periodo == "Últimos 7 días":

    fecha_inicio = fecha_maxima - pd.Timedelta(days=6)
    df = df[df["fecha"] >= fecha_inicio]

elif periodo == "Últimos 30 días":

    fecha_inicio = fecha_maxima - pd.Timedelta(days=29)
    df = df[df["fecha"] >= fecha_inicio]

elif periodo == "Últimos 90 días":

    fecha_inicio = fecha_maxima - pd.Timedelta(days=89)
    df = df[df["fecha"] >= fecha_inicio]

st.caption(
    f"Período seleccionado: {periodo} | "
    f"Registros analizados: {len(df):,}"
)


# ==========================================
# INDICADORES GENERALES
# ==========================================

st.divider()
st.header("📈 Indicadores generales")

total_ventas = df["ingreso_total"].sum()
total_unidades = df["cantidad"].sum()
total_productos = df["producto"].nunique()
total_departamentos = df["departamento"].nunique()

col1, col2, col3, col4 = st.columns(4)

col1.metric("Ingresos", f"${total_ventas:,.2f}")
col2.metric("Unidades vendidas", f"{total_unidades:,.0f}")
col3.metric("Productos", total_productos)
col4.metric("Departamentos", total_departamentos)


# ==========================================
# RENDIMIENTO POR DEPARTAMENTO
# ==========================================

st.divider()
st.header("🏪 Rendimiento por departamento")

ventas_departamento = (
    df.groupby("departamento")["ingreso_total"]
    .sum()
    .sort_values(ascending=False)
)

st.bar_chart(ventas_departamento)


# ==========================================
# EVOLUCIÓN DE INGRESOS
# ==========================================

st.divider()
st.header("📉 Evolución diaria de ingresos")

ventas_diarias = (
    df.groupby(df["fecha"].dt.normalize())["ingreso_total"]
    .sum()
    .sort_index()
)

st.line_chart(ventas_diarias)


# ==========================================
# RANKING DE PRODUCTOS
# ==========================================

st.divider()
st.header("🏆 Top 10 productos por ingresos")

ranking = (
    df.groupby("producto")
    .agg(
        unidades=("cantidad", "sum"),
        ingresos=("ingreso_total", "sum")
    )
    .sort_values("ingresos", ascending=False)
    .head(10)
)

st.dataframe(ranking, use_container_width=True)


# ==========================================
# COMPARACIÓN MENSUAL
# ==========================================

st.divider()
st.header("📊 Comparación mensual")

meses_disponibles = sorted(
    df_completo["fecha"].dt.to_period("M").unique()
)

if len(meses_disponibles) < 2:

    st.info(
        "Se necesitan al menos dos meses de ventas "
        "para realizar una comparación."
    )

else:

    col1, col2 = st.columns(2)

    with col1:
        mes_anterior = st.selectbox(
            "Mes anterior",
            meses_disponibles,
            index=len(meses_disponibles) - 2,
            format_func=lambda x: x.strftime("%B %Y")
        )

    with col2:
        mes_actual = st.selectbox(
            "Mes actual",
            meses_disponibles,
            index=len(meses_disponibles) - 1,
            format_func=lambda x: x.strftime("%B %Y")
        )

    ventas_mes_actual = df_completo[
        df_completo["fecha"].dt.to_period("M") == mes_actual
    ]

    ventas_mes_anterior = df_completo[
        df_completo["fecha"].dt.to_period("M") == mes_anterior
    ]

    ingresos_actual = ventas_mes_actual["ingreso_total"].sum()
    ingresos_anterior = ventas_mes_anterior["ingreso_total"].sum()

    unidades_actual = ventas_mes_actual["cantidad"].sum()
    unidades_anterior = ventas_mes_anterior["cantidad"].sum()

    variacion_ingresos = (
        ((ingresos_actual - ingresos_anterior) / ingresos_anterior) * 100
        if ingresos_anterior != 0 else 0
    )

    variacion_unidades = (
        ((unidades_actual - unidades_anterior) / unidades_anterior) * 100
        if unidades_anterior != 0 else 0
    )

    st.subheader("Resultados de la comparación")

    col1, col2 = st.columns(2)

    with col1:
        st.metric(
            "Ingresos",
            f"${ingresos_actual:,.2f}",
            f"{variacion_ingresos:+.2f}%"
        )

        st.metric(
            "Unidades vendidas",
            f"{unidades_actual:,.0f}",
            f"{variacion_unidades:+.2f}%"
        )

    with col2:
        st.metric(
            "Ingresos del mes anterior",
            f"${ingresos_anterior:,.2f}"
        )

        st.metric(
            "Unidades del mes anterior",
            f"{unidades_anterior:,.0f}"
        )


# ==========================================
# PIE DE PÁGINA
# ==========================================

st.divider()

st.caption(
    "PRI — Panama Retail Intelligence | Prototipo en desarrollo 🇵🇦"
)
