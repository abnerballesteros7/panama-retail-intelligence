"""Offline tests for PRI product payload validation."""
import unittest

from src.products import validate_product_payload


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


if __name__ == "__main__":
    unittest.main()
