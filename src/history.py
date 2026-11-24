import pandas as pd
from pathlib import Path

RUTA_HISTORIAL = Path("data/processed/historial_ventas.csv")

COLUMNAS = [
    "fecha",
    "producto",
    "departamento",
    "cantidad",
    "ingreso_total"
]


def cargar_historial():
    if RUTA_HISTORIAL.exists():
        return pd.read_csv(RUTA_HISTORIAL)

    return pd.DataFrame(columns=COLUMNAS)


def guardar_historial(df):
    RUTA_HISTORIAL.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(RUTA_HISTORIAL, index=False)


def agregar_ventas(nuevas_ventas):
    historial = cargar_historial()

    nuevas_ventas = nuevas_ventas[COLUMNAS].copy()

    combinado = pd.concat(
        [historial, nuevas_ventas],
        ignore_index=True
    )

    combinado["fecha"] = pd.to_datetime(
        combinado["fecha"], errors="coerce"
    )

    combinado["cantidad"] = pd.to_numeric(
        combinado["cantidad"], errors="coerce"
    )

    combinado["ingreso_total"] = pd.to_numeric(
        combinado["ingreso_total"], errors="coerce"
    )

    combinado = combinado.dropna(subset=COLUMNAS)
    combinado = combinado.drop_duplicates(subset=COLUMNAS)

    guardar_historial(combinado)

    return combinado
