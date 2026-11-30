"""Offline tests for PRI CSV import parsing and validation."""
import unittest

import pandas as pd

from src.imports import (
    normalize_headers,
    parse_csv_bytes,
    validate_dataframe,
    validate_import_row,
)


class ImportHeaderTests(unittest.TestCase):
    def test_normalizes_spanish_headers(self):
        self.assertEqual(
            normalize_headers(["Código", "Nombre del producto", "Categoría"]),
            ["sku", "name", "category"],
        )

    def test_rejects_duplicate_normalized_headers(self):
        with self.assertRaises(ValueError):
            normalize_headers(["SKU", "codigo"])


class ImportCsvTests(unittest.TestCase):
    def test_parses_semicolon_csv_and_bom(self):
        frame = parse_csv_bytes(
            "\ufeffCódigo;Fecha;Cantidad;Total\nA-1;2026-11-30;2;5.00\n".encode("utf-8")
        )
        self.assertEqual(list(frame.columns), ["sku", "sale_date", "quantity_sold", "total_amount"])
        self.assertEqual(len(frame), 1)

    def test_rejects_empty_file(self):
        with self.assertRaises(ValueError):
            parse_csv_bytes(b"")


class ImportValidationTests(unittest.TestCase):
    def test_validates_daily_sales_row(self):
        result = validate_import_row("daily_sales", {
            "sku": "A-1",
            "sale_date": "2026-11-30",
            "quantity_sold": "2.5",
            "total_amount": "4.75",
        })
        self.assertEqual(result["quantity_sold"], "2.5")
        self.assertEqual(result["sale_date"], "2026-11-30")

    def test_rejects_negative_inventory(self):
        with self.assertRaises(ValueError):
            validate_import_row("inventory", {
                "sku": "A-1", "stock_quantity": "-2", "minimum_stock": "0"
            })

    def test_rejects_zero_price(self):
        with self.assertRaises(ValueError):
            validate_import_row("prices", {"sku": "A-1", "price": "0"})

    def test_products_require_name(self):
        with self.assertRaises(ValueError):
            validate_import_row("products", {"name": " "})

    def test_dataframe_returns_row_errors(self):
        frame = pd.DataFrame([
            {"sku": "A-1", "sale_date": "2026-11-30", "quantity_sold": "1", "total_amount": "2"},
            {"sku": "A-2", "sale_date": "not-a-date", "quantity_sold": "1", "total_amount": "2"},
        ])
        valid, errors = validate_dataframe("daily_sales", frame)
        self.assertEqual(len(valid), 1)
        self.assertEqual(errors[0]["row"], 3)


if __name__ == "__main__":
    unittest.main()
