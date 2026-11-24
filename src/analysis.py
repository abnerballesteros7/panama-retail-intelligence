import pandas as pd

# Cargar los datos de ventas
df = pd.read_csv("data/raw/ventas.csv")

# Calcular ingresos por producto
ventas_producto = df.groupby("producto").agg(
    cantidad_vendida=("cantidad", "sum"),
    ingresos_totales=("ingreso_total", "sum")
)

# Ordenar productos por ingresos
ventas_producto = ventas_producto.sort_values(
    by="ingresos_totales",
    ascending=False
)

# Mostrar los 10 productos con mayores ingresos
print("\n===== TOP 10 PRODUCTOS DE PRI =====")

print(ventas_producto.head(10))

# Mostrar ingresos generales
print("\n===== RESUMEN GENERAL =====")

print("Productos analizados:", df["producto"].nunique())

print("Unidades vendidas:", df["cantidad"].sum())

print("Ingresos totales: $", round(df["ingreso_total"].sum(), 2))

# =====================================
# ANALISIS POR DEPARTAMENTO
# =====================================

ventas_departamento = df.groupby("departamento").agg(
    cantidad_vendida=("cantidad", "sum"),
    ingresos_totales=("ingreso_total", "sum")
)

# Ordenar departamentos por ingresos
ventas_departamento = ventas_departamento.sort_values(
    by="ingresos_totales",
    ascending=False
)

print("\n===== ANALISIS POR DEPARTAMENTO =====")

print(ventas_departamento)

import matplotlib.pyplot as plt

# Grafico de ingresos por departamento
plt.figure(figsize=(10, 6))

ventas_departamento["ingresos_totales"].plot(
    kind="bar",
    title="Ingresos por departamento - PRI"
)

plt.xlabel("Departamento")
plt.ylabel("Ingresos ($)")
plt.xticks(rotation=45)
plt.tight_layout()

plt.show()

# =====================================
# ANALISIS DE VENTAS POR DIA
# =====================================

ventas_diarias = df.groupby("fecha").agg(
    unidades_vendidas=("cantidad", "sum"),
    ingresos_totales=("ingreso_total", "sum")
)

# Ordenar los días por ingresos
ventas_diarias = ventas_diarias.sort_values(
    by="ingresos_totales",
    ascending=False
)

print("\n===== TOP 10 DIAS CON MAYORES INGRESOS =====")

print(ventas_diarias.head(10))

# =====================================
# EVOLUCION DE INGRESOS DIARIOS
# =====================================

ventas_diarias = ventas_diarias.sort_index()

plt.figure(figsize=(12, 6))

plt.plot(
    ventas_diarias.index,
    ventas_diarias["ingresos_totales"],
    marker="o",
    markersize=3
)

plt.title("Evolución de ingresos diarios - PRI")
plt.xlabel("Fecha")
plt.ylabel("Ingresos ($)")
plt.xticks(rotation=45)
plt.grid(True)
plt.tight_layout()

plt.show()
