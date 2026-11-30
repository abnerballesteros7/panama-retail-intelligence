"""Offline validation tests for Owner organization settings."""
import unittest

from src.organization import (
    _authorized_branches,
    _authorized_organizations,
    make_slug,
    valid_optional_email,
)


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

    def test_organization_scope_requires_manage_permission(self):
        principal = {
            "is_super_admin": False,
            "organizations": [
                {"id": 6, "name": "Org A", "is_active": True},
                {"id": 7, "name": "Org B", "is_active": True},
                {"id": 8, "name": "Inactive", "is_active": False},
            ],
            "permissions_by_organization": {
                "6": ["organization.manage", "branches.manage"],
                "7": ["branches.manage"],
            },
        }
        self.assertEqual(
            [item["id"] for item in _authorized_organizations(principal)],
            [6],
        )

    def test_branch_scope_is_limited_to_authorized_active_organization(self):
        principal = {
            "is_super_admin": False,
            "organizations": [{"id": 6, "name": "Org A", "is_active": True}],
            "branches": [
                {"id": 11, "organization_id": 6, "is_active": True},
                {"id": 12, "organization_id": 7, "is_active": True},
                {"id": 13, "organization_id": 6, "is_active": False},
            ],
            "permissions_by_organization": {
                "6": ["organization.manage", "branches.manage"],
            },
        }
        self.assertEqual(
            [item["id"] for item in _authorized_branches(principal, 6)],
            [11],
        )
        self.assertEqual(_authorized_branches(principal, 7), [])


if __name__ == "__main__":
    unittest.main()
