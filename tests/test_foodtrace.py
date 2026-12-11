"""Pure validation tests for PRI FoodTrace."""
import unittest

from src.foodtrace import parse_consumption_lines


class FoodTraceConsumptionTests(unittest.TestCase):
    def test_parses_multiple_lot_consumptions(self):
        self.assertEqual(
            parse_consumption_lines("120=2.5\n121=10"),
            [
                {"lot_id": 120, "quantity": "2.5"},
                {"lot_id": 121, "quantity": "10"},
            ],
        )

    def test_ignores_blank_lines(self):
        self.assertEqual(
            parse_consumption_lines("\n120=1\n\n"),
            [{"lot_id": 120, "quantity": "1"}],
        )

    def test_rejects_missing_separator(self):
        with self.assertRaisesRegex(ValueError, "formato"):
            parse_consumption_lines("120 1")

    def test_rejects_non_positive_lot_or_quantity(self):
        for value in ("0=1", "120=0", "-1=2", "120=-2"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_consumption_lines(value)

    def test_rejects_duplicate_lots(self):
        with self.assertRaisesRegex(ValueError, "no repitas"):
            parse_consumption_lines("120=1\n120=2")

    def test_rejects_non_numeric_quantity(self):
        with self.assertRaisesRegex(ValueError, "no válidos"):
            parse_consumption_lines("120=abc")

    def test_rejects_empty_consumption(self):
        with self.assertRaisesRegex(ValueError, "al menos un lote"):
            parse_consumption_lines(" \n ")


if __name__ == "__main__":
    unittest.main()
