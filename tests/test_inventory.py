"""Offline tests for PRI inventory validation and movement arithmetic."""
import unittest
from decimal import Decimal

from src.number_format import parse_localized_decimal
from src.inventory import (
    calculate_stock_after,
    validate_inventory_payload,
    validate_movement_payload,
)


class InventoryPayloadTests(unittest.TestCase):
    def test_accepts_integer_and_fractional_quantities(self):
        result = validate_inventory_payload("1,000", "2.5")
        self.assertEqual(result["stock_quantity"], Decimal("1000"))
        self.assertEqual(result["minimum_stock"], Decimal("2.5"))

    def test_parses_thousands_and_decimal_separators(self):
        self.assertEqual(parse_localized_decimal("1,000"), Decimal("1000"))
        self.assertEqual(parse_localized_decimal("1.50"), Decimal("1.50"))
        self.assertEqual(parse_localized_decimal("1,5"), Decimal("1.5"))
        self.assertEqual(parse_localized_decimal("1,000.50"), Decimal("1000.50"))
        self.assertEqual(parse_localized_decimal("1.000,50"), Decimal("1000.50"))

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


class InventoryMovementTests(unittest.TestCase):
    def test_entry_is_positive(self):
        result = validate_movement_payload("entry", "1,000", "Compra recibida")
        self.assertEqual(result["quantity_delta"], Decimal("1000"))

    def test_exit_is_negative(self):
        result = validate_movement_payload("exit", "2.5", "Merma")
        self.assertEqual(result["quantity_delta"], Decimal("-2.5"))

    def test_adjustment_preserves_signed_quantity(self):
        increase = validate_movement_payload("adjustment", "3", "Conteo físico")
        decrease = validate_movement_payload("adjustment", "-3", "Conteo físico")
        self.assertEqual(increase["quantity_delta"], Decimal("3"))
        self.assertEqual(decrease["quantity_delta"], Decimal("-3"))

    def test_rejects_zero_or_negative_entry_and_exit(self):
        for movement_type in ("entry", "exit"):
            with self.assertRaises(ValueError):
                validate_movement_payload(movement_type, 0, "Movimiento")
            with self.assertRaises(ValueError):
                validate_movement_payload(movement_type, -1, "Movimiento")

    def test_rejects_zero_adjustment(self):
        with self.assertRaises(ValueError):
            validate_movement_payload("adjustment", 0, "Conteo físico")

    def test_requires_a_reason_and_limits_reference(self):
        with self.assertRaises(ValueError):
            validate_movement_payload("entry", 1, " ")
        with self.assertRaises(ValueError):
            validate_movement_payload("entry", 1, "Compra", "x" * 161)

    def test_calculates_stock_and_blocks_negative_result(self):
        self.assertEqual(calculate_stock_after("10", "-2.5"), Decimal("7.5"))
        with self.assertRaises(ValueError):
            calculate_stock_after("2", "-3")


if __name__ == "__main__":
    unittest.main()
