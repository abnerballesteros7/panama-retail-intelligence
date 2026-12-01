"""Offline tests for the operational evidence workspace boundary."""
import unittest

from src.operational_evidence import _manageable_branches


class OperationalEvidenceScopeTests(unittest.TestCase):
    def test_only_active_branches_in_manageable_organizations_are_listed(self):
        principal = {
            "organizations": [{"id": 7, "is_active": True}],
            "branches": [
                {"id": 11, "organization_id": 7, "is_active": True},
                {"id": 12, "organization_id": 7, "is_active": False},
                {"id": 13, "organization_id": 8, "is_active": True},
            ],
            "permissions_by_organization": {
                "7": ["branches.manage"],
                "8": [],
            },
            "permissions_by_branch": {},
            "is_super_admin": False,
        }
        self.assertEqual(
            [branch["id"] for branch in _manageable_branches(principal)],
            [11],
        )

    def test_no_branch_is_exposed_without_manage_permission(self):
        principal = {
            "organizations": [{"id": 7, "is_active": True}],
            "branches": [
                {"id": 11, "organization_id": 7, "is_active": True},
            ],
            "permissions_by_organization": {"7": ["organization.manage"]},
            "permissions_by_branch": {},
            "is_super_admin": False,
        }
        self.assertEqual(_manageable_branches(principal), [])

    def test_empty_or_invalid_branch_scope_fails_closed(self):
        self.assertEqual(_manageable_branches({}), [])
        self.assertEqual(
            _manageable_branches({
                "branches": [{"id": None, "organization_id": 7, "is_active": True}],
                "permissions_by_organization": {"7": ["branches.manage"]},
                "is_super_admin": False,
            }),
            [],
        )


if __name__ == "__main__":
    unittest.main()
