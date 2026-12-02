"""Regression tests for tenant administration page authorization boundaries."""

import unittest
from unittest.mock import Mock, patch

from src import organization, user_access_requests


class TenantAdministrationPageAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.supabase = Mock()
        self.principal = {
            "is_super_admin": False,
            "organizations": [
                {"id": 6, "name": "Organización visible", "is_active": True}
            ],
            "branches": [
                {
                    "id": 11,
                    "organization_id": 6,
                    "name": "Sucursal visible",
                    "is_active": True,
                }
            ],
            "permissions_by_organization": {"6": []},
            "permissions_by_branch": {"11": []},
        }

    def _assert_denied_before_database_access(self, module, render):
        with patch.object(module.st, "info"):
            render()
        self.supabase.table.assert_not_called()
        self.supabase.rpc.assert_not_called()

    def test_organization_settings_stop_without_organization_manage(self):
        self._assert_denied_before_database_access(
            organization,
            lambda: organization.render_organization_page(
                self.supabase, self.principal
            ),
        )

    def test_owner_access_requests_stop_without_organization_manage(self):
        self._assert_denied_before_database_access(
            user_access_requests,
            lambda: user_access_requests.render_owner_access_requests(
                self.supabase, self.principal
            ),
        )

    def test_inactive_organization_cannot_open_owner_administration(self):
        principal = {
            **self.principal,
            "organizations": [
                {"id": 6, "name": "Organización inactiva", "is_active": False}
            ],
            "permissions_by_organization": {
                "6": ["organization.manage", "branches.manage"]
            },
        }
        with patch.object(organization.st, "info"):
            organization.render_organization_page(self.supabase, principal)
        self.supabase.table.assert_not_called()

    def test_access_requests_stop_without_branch_manage(self):
        principal = {
            **self.principal,
            "permissions_by_organization": {"6": ["organization.manage"]},
        }
        with patch.object(user_access_requests.st, "warning"):
            user_access_requests.render_owner_access_requests(
                self.supabase, principal
            )
        self.supabase.table.assert_not_called()
        self.supabase.rpc.assert_not_called()


if __name__ == "__main__":
    unittest.main()
