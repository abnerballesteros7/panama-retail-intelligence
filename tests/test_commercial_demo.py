import pandas as pd
import pytest

from src.commercial_demo import DemoDataError, normalize_demo_data


def test_normalize_demo_data_converts_dates_and_sorts_rows():
    source = pd.DataFrame(
        [
            {
                "fecha": "2026-08-02",
                "producto": "Leche",
                "departamento": "Lácteos",
                "cantidad": "4",
                "ingreso_total": "6.00",
            },
            {
                "fecha": "2026-08-01",
                "producto": "Arroz",
                "departamento": "Abarrotes",
                "cantidad": "3",
                "ingreso_total": "4.50",
            },
        ]
    )

    result = normalize_demo_data(source)

    assert result["fecha"].is_monotonic_increasing
    assert result["cantidad"].tolist() == [3, 4]
    assert result["ingreso_total"].tolist() == [4.5, 6.0]


def test_normalize_demo_data_rejects_missing_columns():
    source = pd.DataFrame(
        [{"fecha": "2026-08-01", "producto": "Arroz"}]
    )

    with pytest.raises(DemoDataError, match="Faltan columnas"):
        normalize_demo_data(source)


def test_normalize_demo_data_rejects_invalid_numeric_values():
    source = pd.DataFrame(
        [
            {
                "fecha": "2026-08-01",
                "producto": "Arroz",
                "departamento": "Abarrotes",
                "cantidad": "no-es-numero",
                "ingreso_total": "4.50",
            }
        ]
    )

    with pytest.raises(DemoDataError, match="inválidos"):
        normalize_demo_data(source)


def test_normalize_demo_data_rejects_negative_values():
    source = pd.DataFrame(
        [
            {
                "fecha": "2026-08-01",
                "producto": "Arroz",
                "departamento": "Abarrotes",
                "cantidad": -1,
                "ingreso_total": 4.50,
            }
        ]
    )

    with pytest.raises(DemoDataError, match="negativos"):
        normalize_demo_data(source)
