import pandas as pd
import numpy as np
from datetime import datetime

# Datos básicos del supermercado
productos = [
    {"producto": "Arroz", "departamento": "Abarrotes", "precio": 1.25},
    {"producto": "Frijoles", "departamento": "Abarrotes", "precio": 1.50},
    {"producto": "Azúcar", "departamento": "Abarrotes", "precio": 1.10},
    {"producto": "Leche", "departamento": "Lácteos", "precio": 1.75},
    {"producto": "Queso", "departamento": "Lácteos", "precio": 3.50},
    {"producto": "Yogur", "departamento": "Lácteos", "precio": 1.25},
    {"producto": "Pollo", "departamento": "Carnes", "precio": 3.25},
    {"producto": "Carne molida", "departamento": "Carnes", "precio": 4.50},
    {"producto": "Chuleta", "departamento": "Carnes", "precio": 3.75},
    {"producto": "Tomate", "departamento": "Frutas y verduras", "precio": 1.20},
    {"producto": "Papa", "departamento": "Frutas y verduras", "precio": 1.00},
    {"producto": "Cebolla", "departamento": "Frutas y verduras", "precio": 1.30},
    {"producto": "Soda", "departamento": "Bebidas", "precio": 1.00},
    {"producto": "Agua", "departamento": "Bebidas", "precio": 0.75},
    {"producto": "Jugo", "departamento": "Bebidas", "precio": 1.25},
    {"producto": "Pan", "departamento": "Panadería", "precio": 0.50},
    {"producto": "Dulce", "departamento": "Panadería", "precio": 1.00},
    {"producto": "Galletas", "departamento": "Panadería", "precio": 1.25},
    {"producto": "Pasta", "departamento": "Abarrotes", "precio": 1.15},
    {"producto": "Aceite", "departamento": "Abarrotes", "precio": 2.50},
    {"producto": "Harina", "departamento": "Abarrotes", "precio": 1.00},
    {"producto": "Mantequilla", "departamento": "Lácteos", "precio": 2.25},
    {"producto": "Crema", "departamento": "Lácteos", "precio": 1.75},
    {"producto": "Salchicha", "departamento": "Carnes", "precio": 2.00},
    {"producto": "Jamón", "departamento": "Carnes", "precio": 3.00},
    {"producto": "Manzana", "departamento": "Frutas y verduras", "precio": 0.75},
    {"producto": "Zanahoria", "departamento": "Frutas y verduras", "precio": 1.10},
    {"producto": "Café", "departamento": "Bebidas", "precio": 3.50},
    {"producto": "Té", "departamento": "Bebidas", "precio": 1.50},
    {"producto": "Bizcocho", "departamento": "Panadería", "precio": 1.75},
]

# Convertir productos en una tabla
df_productos = pd.DataFrame(productos)

print("PRODUCTOS DEL SUPERMERCADO")
print(df_productos)

print("\nTotal de productos:", len(df_productos))
print("Departamentos:", df_productos["departamento"].nunique())

# Generar 90 días de ventas simuladas

ventas = []

fechas = pd.date_range(
    start="2026-08-01",
    periods=90,
    freq="D"
)

for fecha in fechas:
    for _, producto in df_productos.iterrows():

        cantidad = np.random.randint(1, 30)

        precio = producto["precio"]

        ingreso = cantidad * precio

        ventas.append({
            "fecha": fecha,
            "producto": producto["producto"],
            "departamento": producto["departamento"],
            "cantidad": cantidad,
            "precio_unitario": precio,
            "ingreso_total": round(ingreso, 2)
        })

# Convertir ventas en una tabla
df_ventas = pd.DataFrame(ventas)

print("\nREGISTROS DE VENTAS GENERADOS")
print(df_ventas.head(10))

print("\nTotal de registros:", len(df_ventas))
print("Días registrados:", df_ventas["fecha"].nunique())
print("Productos registrados:", df_ventas["producto"].nunique())

print("\nIngresos totales simulados:")
print(round(df_ventas["ingreso_total"].sum(), 2))

# Guardar los datos de ventas
df_ventas.to_csv("data/raw/ventas.csv", index=False)

print("\nArchivo ventas.csv guardado correctamente.")
