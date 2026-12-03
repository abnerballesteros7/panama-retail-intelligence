"""Validation tests for the PRI price-history module."""
import unittest
from decimal import Decimal

from src.prices import validate_price


class PriceValidationTests(unittest.TestCase):
    def test_valid_price_is_decimal(self):
        self.assertEqual(validate_price("3.50"), Decimal("3.50"))

    def test_accepts_common_locale_formats(self):
        self.assertEqual(validate_price("1,000.50"), Decimal("1000.50"))
        self.assertEqual(validate_price("1.000,50"), Decimal("1000.50"))
        self.assertEqual(validate_price("1,5"), Decimal("1.5"))

    def test_integer_price_is_valid(self):
        self.assertEqual(validate_price(12), Decimal("12"))

    def test_zero_and_negative_prices_are_rejected(self):
        for value in (0, -1, "-0.01"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    validate_price(value)

    def test_non_numeric_price_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_price("abc")

    def test_non_finite_price_is_rejected(self):
        for value in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    validate_price(value)

    def test_more_than_four_decimals_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_price("1.12345")

    def test_extreme_price_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_price("1000000000000")


if __name__ == "__main__":
    unittest.main()
