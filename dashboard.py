
import streamlit as st
import pandas as pd

# Configuración de la página
st.set_page_config(
    page_title="PRI | Panama Retail Intelligence",
    page_icon="📊",
    layout="wide"
)

# Cargar datos
@st.cache_data
def cargar_datos():
    return pd.read_csv("data/raw/ventas.csv")

df = cargar_datos()

# Preparar datos
df["fecha"] = pd.to_datetime(df["fecha"])

total_ventas = df["ingreso_total"].sum()
total_unidades = df["cantidad"].sum()
total_productos = df["producto"].nunique()
total_departamentos = df["departamento"].nunique()

# Encabezado
st.title("📊 Panama Retail Intelligence")
st.subheader("Sistema inteligente de análisis para supermercados")
st.info("Datos sintéticos de demostración. No representan ventas reales.")

st.divider()

# Indicadores principales
st.header("Indicadores generales")

col1, col2, col3, col4 = st.columns(4)

col1.metric("Ingresos simulados", f"${total_ventas:,.2f}")
col2.metric("Unidades vendidas", f"{total_unidades:,}")
col3.metric("Productos", total_productos)
col4.metric("Departamentos", total_departamentos)

st.divider()

# Análisis por departamento
st.header("Rendimiento por departamento")

ventas_departamento = (
    df.groupby("departamento")["ingreso_total"]
    .sum()
    .sort_values(ascending=False)
)

st.bar_chart(ventas_departamento)

st.divider()

# Evolución de ventas
st.header("Evolución diaria de ingresos")

ventas_diarias = (
    df.groupby("fecha")["ingreso_total"]
    .sum()
    .sort_index()
)

st.line_chart(ventas_diarias)

st.divider()

# Ranking de productos
st.header("Top 10 productos por ingresos")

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

st.caption("PRI — Panama Retail Intelligence | Prototipo en desarrollo")
