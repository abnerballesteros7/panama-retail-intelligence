import pandas as pd

# Cargar datos de ventas
df = pd.read_csv("data/raw/ventas.csv")


# =====================================
# RANKING 1: PRODUCTOS POR INGRESOS
# =====================================

ranking_productos = df.groupby("producto").agg(
    unidades_vendidas=("cantidad", "sum"),
    ingresos=("ingreso_total", "sum")
).sort_values(
    by="ingresos",
    ascending=False
)

ranking_productos.insert(
    0, "posicion", range(1, len(ranking_productos) + 1)
)

print("\n===== RANKING DE PRODUCTOS =====")
print(ranking_productos.head(10).to_string())


# =====================================
# RANKING 2: DEPARTAMENTOS
# =====================================

ranking_departamentos = df.groupby("departamento").agg(
    unidades_vendidas=("cantidad", "sum"),
    ingresos=("ingreso_total", "sum")
).sort_values(
    by="ingresos",
    ascending=False
)

ranking_departamentos.insert(
    0, "posicion", range(1, len(ranking_departamentos) + 1)
)

print("\n===== RANKING DE DEPARTAMENTOS =====")
print(ranking_departamentos.to_string())


# =====================================
# RANKING 3: DIAS CON MAYORES INGRESOS
# =====================================

ranking_dias = df.groupby("fecha").agg(
    unidades_vendidas=("cantidad", "sum"),
    ingresos=("ingreso_total", "sum")
).sort_values(
    by="ingresos",
    ascending=False
)

ranking_dias.insert(
    0, "posicion", range(1, len(ranking_dias) + 1)
)

print("\n===== RANKING DE DIAS =====")
print(ranking_dias.head(10).to_string())


# =====================================
# RANKING 4: PRODUCTOS MAS VENDIDOS
# =====================================

ranking_unidades = df.groupby("producto").agg(
    unidades_vendidas=("cantidad", "sum"),
    ingresos=("ingreso_total", "sum")
).sort_values(
    by="unidades_vendidas",
    ascending=False
)

ranking_unidades.insert(
    0, "posicion", range(1, len(ranking_unidades) + 1)
)

print("\n===== PRODUCTOS MAS VENDIDOS =====")
print(ranking_unidades.head(10).to_string())


# =====================================
# RANKING 5: PRODUCTOS MENOS VENDIDOS
# =====================================

ranking_menos_vendidos = df.groupby("producto").agg(
    unidades_vendidas=("cantidad", "sum"),
    ingresos=("ingreso_total", "sum")
).sort_values(
    by="unidades_vendidas",
    ascending=True
)

ranking_menos_vendidos.insert(
    0, "posicion", range(1, len(ranking_menos_vendidos) + 1)
)

print("\n===== PRODUCTOS MENOS VENDIDOS =====")
print(ranking_menos_vendidos.head(10).to_string())


print("\n===== INFORME PRI COMPLETADO =====")

# =====================================
# EXPORTAR RANKINGS A ARCHIVOS CSV
# =====================================

ranking_productos.to_csv(
    "reports/ranking_productos.csv"
)

ranking_departamentos.to_csv(
    "reports/ranking_departamentos.csv"
)

ranking_dias.to_csv(
    "reports/ranking_dias.csv"
)

ranking_unidades.to_csv(
    "reports/productos_mas_vendidos.csv"
)

ranking_menos_vendidos.to_csv(
    "reports/productos_menos_vendidos.csv"
)

print("\nLos cinco informes fueron exportados correctamente.")
