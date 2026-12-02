"""Streamlit-level smoke tests for the isolated commercial demo."""
from datetime import datetime
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

from src import commercial_demo


def _demo_rows() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "fecha": datetime(2026, 11, 1),
                "producto": "Arroz",
                "departamento": "Abarrotes",
                "cantidad": 10,
                "ingreso_total": 15.0,
            },
            {
                "fecha": datetime(2026, 11, 2),
                "producto": "Leche",
                "departamento": "Lácteos",
                "cantidad": 5,
                "ingreso_total": 8.5,
            },
        ]
    )


def test_commercial_demo_renders_dashboard_from_synthetic_data(monkeypatch):
    monkeypatch.setattr(
        commercial_demo,
        "load_demo_sales",
        _demo_rows,
    )

    app = AppTest.from_file(
        str(Path(__file__).parent / "fixtures" / "commercial_demo_app.py")
    ).run()

    assert not app.exception
    markdown = "\\n".join(element.value for element in app.markdown)
    assert "Dashboard ejecutivo" in markdown
    assert "MODO DEMOSTRACIÓN" in markdown
    assert "No representan a Super Carnes" in markdown
    assert len(app.date_input) == 1
    assert len(app.download_button) == 1
    assert len(app.line_chart) == 1
    assert len(app.bar_chart) == 2


def test_commercial_demo_fails_closed_when_synthetic_data_is_invalid(monkeypatch):
    def fail_to_load():
        raise commercial_demo.DemoDataError("dataset de prueba inválido")

    monkeypatch.setattr(commercial_demo, "load_demo_sales", fail_to_load)

    app = AppTest.from_file(\n        str(Path(__file__).parent / "fixtures" / "commercial_demo_app.py")\n    ).run()

    assert not app.exception
    assert any("dataset de prueba inválido" in item.value for item in app.error)
    assert len(app.download_button) == 0
