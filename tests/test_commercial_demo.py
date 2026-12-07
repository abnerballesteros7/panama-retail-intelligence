import unittest

import pandas as pd

from src.commercial_demo import DemoDataError, normalize_demo_data


class CommercialDemoDataTests(unittest.TestCase):
    def test_normalize_demo_data_converts_dates_and_sorts_rows(self):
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

        self.assertTrue(result["fecha"].is_monotonic_increasing)
        self.assertEqual(result["cantidad"].tolist(), [3, 4])
        self.assertEqual(result["ingreso_total"].tolist(), [4.5, 6.0])

    def test_normalize_demo_data_rejects_missing_columns(self):
        source = pd.DataFrame(
            [{"fecha": "2026-08-01", "producto": "Arroz"}]
        )

        with self.assertRaisesRegex(DemoDataError, "Faltan columnas"):
            normalize_demo_data(source)

    def test_normalize_demo_data_rejects_invalid_numeric_values(self):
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

        with self.assertRaisesRegex(DemoDataError, "inválidos"):
            normalize_demo_data(source)

    def test_normalize_demo_data_rejects_negative_values(self):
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

        with self.assertRaisesRegex(DemoDataError, "negativos"):
            normalize_demo_data(source)


    def test_normalize_demo_data_rejects_non_finite_numeric_values(self):
        for invalid_value in (float("inf"), float("-inf")):
            with self.subTest(invalid_value=invalid_value):
                source = pd.DataFrame(
                    [
                        {
                            "fecha": "2026-08-01",
                            "producto": "Arroz",
                            "departamento": "Abarrotes",
                            "cantidad": 3,
                            "ingreso_total": invalid_value,
                        }
                    ]
                )

                with self.assertRaisesRegex(DemoDataError, "no finitos"):
                    normalize_demo_data(source)


if __name__ == "__main__":
    unittest.main()
