"""Tests for the local CSV input adapter used by PRI Neural Engine."""
import tempfile
import unittest
from pathlib import Path

from tools.pri_neural_engine.train_demand_from_csv import load_daily_series_csv


class NeuralEngineCsvTrainerTests(unittest.TestCase):
    def test_reads_utf8_csv_with_required_columns(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "series.csv"
            path.write_text(
                "branch_id,product_id,sale_date,units_sold\n"
                "12,99,2026-01-01,3.5\n",
                encoding="utf-8",
            )
            rows = load_daily_series_csv(path)
        self.assertEqual(rows, [{
            "branch_id": 12,
            "product_id": 99,
            "sale_date": "2026-01-01",
            "units_sold": 3.5,
        }])

    def test_rejects_missing_columns_and_invalid_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "series.csv"
            path.write_text("branch_id,product_id,sale_date\n12,99,2026-01-01\n")
            with self.assertRaisesRegex(ValueError, "Faltan columnas"):
                load_daily_series_csv(path)
            path.write_text(
                "branch_id,product_id,sale_date,units_sold\n"
                "12,99,2026-01-01,no-numero\n"
            )
            with self.assertRaisesRegex(ValueError, "fila 2"):
                load_daily_series_csv(path)

    def test_rejects_missing_file_and_oversized_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "series.csv"
            with self.assertRaisesRegex(ValueError, "No se encontró"):
                load_daily_series_csv(path)
            path.write_bytes(b"x" * (2 * 1024 * 1024 + 1))
            with self.assertRaisesRegex(ValueError, "2 MB"):
                load_daily_series_csv(path)


if __name__ == "__main__":
    unittest.main()
