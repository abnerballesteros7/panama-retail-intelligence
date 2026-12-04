"""Focused regression tests for the large product catalog helpers."""

import unittest

from src.products import latest_price_map, validate_product_payload


class ProductCatalogHelperTests(unittest.TestCase):
    def test_product_payload_requires_nonempty_name(self):
        with self.assertRaisesRegex(ValueError, "nombre"):
            validate_product_payload({"name": "   "})

    def test_product_payload_trims_optional_fields_and_converts_blanks_to_none(self):
        payload = validate_product_payload({
            "name": "  Arroz familiar  ",
            "sku": "  CLB-00001 ",
            "barcode": "",
            "brand": " Marca ",
            "category": None,
            "unit": " caja ",
        })
        self.assertEqual(payload, {
            "name": "Arroz familiar",
            "sku": "CLB-00001",
            "barcode": None,
            "brand": "Marca",
            "category": None,
            "unit": "caja",
        })

    def test_product_payload_rejects_oversized_fields(self):
        with self.assertRaisesRegex(ValueError, "sku"):
            validate_product_payload({"name": "Producto", "sku": "X" * 161})

    def test_latest_price_map_keeps_first_record_for_branch_product_pair(self):
        records = [
            {"supermarket_id": 12, "product_id": 50, "price": "2.50"},
            {"supermarket_id": 12, "product_id": 50, "price": "2.75"},
            {"supermarket_id": 13, "product_id": 50, "price": "3.00"},
        ]
        self.assertEqual(latest_price_map(records), {
            (12, 50): "2.50",
            (13, 50): "3.00",
        })

    def test_product_payload_accepts_maximum_name_length(self):
        payload = validate_product_payload({"name": "P" * 240})
        self.assertEqual(len(payload["name"]), 240)

    def test_product_payload_rejects_name_over_limit(self):
        with self.assertRaisesRegex(ValueError, "nombre"):
            validate_product_payload({"name": "P" * 241})

    def test_latest_price_map_does_not_mix_branch_prices(self):
        records = [
            {"supermarket_id": 12, "product_id": 50, "price": "1.25"},
            {"supermarket_id": 12, "product_id": 51, "price": "2.25"},
        ]
        result = latest_price_map(records)
        self.assertEqual(result[(12, 50)], "1.25")
        self.assertEqual(result[(12, 51)], "2.25")


if __name__ == "__main__":
    unittest.main()
