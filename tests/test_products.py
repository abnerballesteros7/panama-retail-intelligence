"""Offline tests for PRI product payload validation and catalog price mapping."""
import unittest

from src.products import latest_price_map, validate_product_payload


class ProductPayloadTests(unittest.TestCase):
    def test_required_name_is_trimmed(self):
        payload = validate_product_payload({"name": "  Leche entera  "})
        self.assertEqual(payload["name"], "Leche entera")

    def test_optional_fields_are_normalized(self):
        payload = validate_product_payload({
            "name": "Arroz",
            "sku": " A-001 ",
            "barcode": "",
            "brand": "  Marca X ",
            "category": None,
            "unit": " kg ",
        })
        self.assertEqual(payload["sku"], "A-001")
        self.assertIsNone(payload["barcode"])
        self.assertEqual(payload["brand"], "Marca X")
        self.assertIsNone(payload["category"])
        self.assertEqual(payload["unit"], "kg")

    def test_empty_name_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_product_payload({"name": "   "})

    def test_name_length_is_limited(self):
        with self.assertRaises(ValueError):
            validate_product_payload({"name": "x" * 241})

    def test_optional_field_length_is_limited(self):
        with self.assertRaises(ValueError):
            validate_product_payload({"name": "Producto", "sku": "x" * 161})


class LatestProductPriceTests(unittest.TestCase):
    def test_uses_newest_price_for_each_branch_and_product(self):
        records = [
            {"supermarket_id": 12, "product_id": 42, "price": "2.50", "recorded_at": "2026-12-03T04:40:00Z"},
            {"supermarket_id": 12, "product_id": 42, "price": "2.25", "recorded_at": "2026-12-02T04:40:00Z"},
            {"supermarket_id": 13, "product_id": 42, "price": "3.00", "recorded_at": "2026-12-03T04:41:00Z"},
        ]
        result = latest_price_map(records)
        self.assertEqual(result[(12, 42)], "2.50")
        self.assertEqual(result[(13, 42)], "3.00")

    def test_empty_history_returns_empty_mapping(self):
        self.assertEqual(latest_price_map([]), {})


if __name__ == "__main__":
    unittest.main()
