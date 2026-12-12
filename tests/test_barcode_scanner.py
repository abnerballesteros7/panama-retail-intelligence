"""Tests for PRI barcode capture normalization."""
import unittest

from src.barcode_scanner import normalize_barcode_value


class BarcodeNormalizationTests(unittest.TestCase):
    def test_preserves_leading_zeroes(self):
        self.assertEqual(normalize_barcode_value(" 0012345678905 "), "0012345678905")

    def test_rejects_empty_values(self):
        with self.assertRaises(ValueError):
            normalize_barcode_value(" ")

    def test_rejects_overlong_values(self):
        with self.assertRaises(ValueError):
            normalize_barcode_value("1" * 161)

    def test_rejects_control_characters(self):
        with self.assertRaises(ValueError):
            normalize_barcode_value("123\n456")


if __name__ == "__main__":
    unittest.main()
