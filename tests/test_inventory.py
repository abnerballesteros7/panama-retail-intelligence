"""Offline tests for PRI inventory validation."""
import unittest
from decimal import Decimal

from src.inventory import validate_inventory_payload


class InventoryPayloadTests(unittest.TestCase):
    def test_accepts_integer_and_fractional_quantities(self):
        result = validate_inventory_payload("12", "2.5")
        self.assertEqual(result["stock_quantity"], Decimal("12"))
        self.assertEqual(result["minimum_stock"], Decimal("2.5"))

    def test_accepts_zero(self):
        result = validate_inventory_payload(0, 0)
        self.assertEqual(result["stock_quantity"], Decimal("0"))
        self.assertEqual(result["minimum_stock"], Decimal("0"))

    def test_rejects_negative_stock(self):
        with self.assertRaises(ValueError):
            validate_inventory_payload(-1, 0)

    def test_rejects_negative_minimum(self):
        with self.assertRaises(ValueError):
            validate_inventory_payload(10, -1)

    def test_rejects_non_numeric_values(self):
        with self.assertRaises(ValueError):
            validate_inventory_payload("mucho", 0)

    def test_rejects_infinite_values(self):
        with self.assertRaises(ValueError):
            validate_inventory_payload(float("inf"), 0)

    def test_rejects_extreme_values(self):
        with self.assertRaises(ValueError):
            validate_inventory_payload("1000000000000", 0)


if __name__ == "__main__":
    unittest.main()
