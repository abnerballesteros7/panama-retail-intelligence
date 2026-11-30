"""Offline validation tests for Owner organization settings."""
import unittest

from src.organization import make_slug, valid_optional_email


class OrganizationValidationTests(unittest.TestCase):
    def test_slug_normalizes_accents_and_punctuation(self):
        self.assertEqual(
            make_slug("Supermercado El Panamá - Santiago"),
            "supermercado-el-panama-santiago",
        )

    def test_slug_rejects_empty_or_non_ascii_only_input(self):
        self.assertEqual(make_slug(""), "")
        self.assertEqual(make_slug("東京"), "")

    def test_optional_email_accepts_blank_value(self):
        self.assertTrue(valid_optional_email(""))
        self.assertTrue(valid_optional_email("   "))

    def test_optional_email_accepts_valid_address(self):
        self.assertTrue(valid_optional_email("contacto@ejemplo.com"))

    def test_optional_email_rejects_invalid_address(self):
        self.assertFalse(valid_optional_email("correo-invalido"))
        self.assertFalse(valid_optional_email("correo@"))
        self.assertFalse(valid_optional_email("@ejemplo.com"))


if __name__ == "__main__":
    unittest.main()
