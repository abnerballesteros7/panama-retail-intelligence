"""UI authorization tests for Owner access-request entry points."""
import unittest
from unittest.mock import patch

from src.user_access_requests import render_owner_access_requests


class DenyDatabaseClient:
    def __init__(self):
        self.table_calls = []

    def table(self, name):
        self.table_calls.append(name)
        raise AssertionError(
            f"Unauthorized Owner page must not query Supabase table {name!r}"
        )


class OwnerAccessRequestUiAuthorizationTests(unittest.TestCase):
    def test_owner_without_organization_manage_never_reaches_database_or_form(self):
        supabase = DenyDatabaseClient()
        principal = {
            "is_super_admin": False,
            "organizations": [
                {"id": 6, "name": "Org A", "is_active": True},
            ],
            "branches": [
                {"id": 11, "organization_id": 6, "is_active": True},
            ],
            "permissions_by_organization": {
                "6": ["branches.manage"],
            },
        }

        with patch("src.user_access_requests.st.info") as info, patch(
            "src.user_access_requests.st.subheader"
        ) as subheader:
            render_owner_access_requests(supabase, principal)

        self.assertEqual(supabase.table_calls, [])
        info.assert_called_once()
        subheader.assert_not_called()

    def test_owner_with_no_active_managed_branch_never_reaches_database_or_form(self):
        supabase = DenyDatabaseClient()
        principal = {
            "is_super_admin": False,
            "organizations": [
                {"id": 6, "name": "Org A", "is_active": True},
            ],
            "branches": [
                {"id": 12, "organization_id": 6, "is_active": False},
                {"id": 13, "organization_id": 7, "is_active": True},
            ],
            "permissions_by_organization": {
                "6": ["organization.manage", "branches.manage"],
            },
        }

        with patch("src.user_access_requests.st.warning") as warning, patch(
            "src.user_access_requests.st.subheader"
        ) as subheader:
            render_owner_access_requests(supabase, principal)

        self.assertEqual(supabase.table_calls, [])
        warning.assert_called_once()
        subheader.assert_called_once_with("Solicitar acceso para un colaborador")


if __name__ == "__main__":
    unittest.main()
