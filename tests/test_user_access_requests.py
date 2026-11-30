"""Offline validation for Owner-submitted access requests."""
import unittest

from src.user_access_requests import (
    ALLOWED_REQUEST_ROLES,
    _active_organization_branches,
    _active_owner_organizations,
    valid_email,
)


class UserAccessRequestValidationTests(unittest.TestCase):
    def test_valid_email(self):
        self.assertTrue(valid_email("person@example.com"))
        self.assertTrue(valid_email("person.name+pri@company.com"))

    def test_invalid_email(self):
        self.assertFalse(valid_email(""))
        self.assertFalse(valid_email("not-an-email"))
        self.assertFalse(valid_email("person@"))
        self.assertFalse(valid_email("@company.com"))

    def test_only_non_privileged_organization_roles_can_be_requested(self):
        self.assertEqual(
            ALLOWED_REQUEST_ROLES,
            ("manager", "analyst", "employee"),
        )
        self.assertNotIn("owner", ALLOWED_REQUEST_ROLES)
        self.assertNotIn("super_admin", ALLOWED_REQUEST_ROLES)

    def test_owner_scope_only_includes_active_managed_organizations(self):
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
            [org["id"] for org in _active_owner_organizations(principal)],
            [6],
        )

    def test_branch_scope_is_limited_to_selected_active_organization(self):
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
            [
                branch["id"]
                for branch in _active_organization_branches(principal, 6)
            ],
            [11],
        )
        self.assertEqual(
            _active_organization_branches(principal, 7),
            [],
        )


if __name__ == "__main__":
    unittest.main()
