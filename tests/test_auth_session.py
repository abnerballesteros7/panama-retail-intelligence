"""Offline tests for PRI authentication, session revalidation, and branch authorization and role consistency.

Run with: python -m unittest discover -s tests -p 'test_auth_session.py' -v
No live Supabase project, SMTP provider, or credentials are required.
"""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from src.auth import validate_session


USER_ID = "user-123"


class FakeResponse:
    def __init__(self, data):
        self.data = data


class FakeQuery:
    def __init__(self, rows):
        self.rows = rows
        self.filters = []
        self.single_result = False
        self.start = 0
        self.end = None
        self.ranges = []

    def select(self, _columns):
        return self

    def eq(self, column, value):
        self.filters.append(("eq", column, value))
        return self

    def in_(self, column, values):
        self.filters.append(("in", column, list(values)))
        return self

    def order(self, _column):
        return self

    def range(self, start, end):
        self.start = start
        self.end = end
        self.ranges.append((start, end))
        return self

    def single(self):
        self.single_result = True
        return self

    def execute(self):
        rows = list(self.rows)
        for kind, column, value in self.filters:
            if kind == "eq":
                rows = [row for row in rows if row.get(column) == value]
            elif kind == "in":
                rows = [row for row in rows if row.get(column) in value]
        if self.single_result:
            return FakeResponse(rows[0] if len(rows) == 1 else None)
        if self.end is not None:
            rows = rows[self.start:self.end + 1]
        return FakeResponse(rows)


class FakeAuth:
    def __init__(self, user_id=USER_ID, raises=False):
        self.user_id = user_id
        self.raises = raises
        self.signed_out = False

    def get_user(self):
        if self.raises:
            raise RuntimeError("expired or invalid session")
        user = (
            SimpleNamespace(id=self.user_id, email="user@example.com")
            if self.user_id else None
        )
        return SimpleNamespace(user=user)

    def sign_out(self):
        self.signed_out = True


class FakeSupabase:
    def __init__(self, tables, user_id=USER_ID, auth_raises=False):
        self.tables = tables
        self.auth = FakeAuth(user_id=user_id, raises=auth_raises)
        self.queried_tables = []
        self.queries = {}

    def table(self, name):
        self.queried_tables.append(name)
        query = FakeQuery(self.tables.get(name, []))
        self.queries.setdefault(name, []).append(query)
        return query


def session_state(role="super_admin", active=True):
    return {
        "user": {"id": USER_ID, "email": "cached@example.com"},
        "profile": {
            "id": USER_ID,
            "full_name": "Cached User",
            "role": role,
            "is_active": active,
            "supermarket_id": None,
        },
    }


def tables_for(role="super_admin", active=True, org_active=True, membership=True):
    return {
        "profiles": [{
            "id": USER_ID,
            "full_name": "Fresh User",
            "role": role,
            "is_active": active,
            "supermarket_id": None,
        }],
        "organization_members": (
            [{
                "user_id": USER_ID,
                "organization_id": 6,
                "role": role,
                "is_active": True,
            }]
            if membership else []
        ),
        "organizations": [{
            "id": 6,
            "is_active": org_active,
        }],
        "user_supermarket_access": [{
            "user_id": USER_ID,
            "supermarket_id": 60,
            "is_active": True,
        }],
        "Supermarkets": [{
            "id": 60,
            "organization_id": 6,
            "is_active": True,
        }],
    }


class PriAuthSessionTests(unittest.TestCase):
    def test_verified_auth_user_matches_expected_link_identity(self):
        from src.auth import _get_verified_auth_user

        supabase = FakeSupabase(tables_for())

        user = _get_verified_auth_user(supabase, USER_ID)

        self.assertEqual(user.id, USER_ID)

    def test_verified_auth_user_rejects_different_link_identity(self):
        from src.auth import _get_verified_auth_user

        supabase = FakeSupabase(tables_for(), user_id="different-user")

        with self.assertRaises(PermissionError):
            _get_verified_auth_user(supabase, USER_ID)

    def test_verified_auth_user_rejects_missing_expected_identity(self):
        from src.auth import _get_verified_auth_user

        supabase = FakeSupabase(tables_for())

        with self.assertRaises(PermissionError):
            _get_verified_auth_user(supabase, "")

    def test_valid_super_admin_session_refreshes_profile(self):
        state = session_state()
        supabase = FakeSupabase(tables_for())

        with patch("src.auth.st.session_state", state):
            self.assertTrue(validate_session(supabase))

        self.assertEqual(state["profile"]["full_name"], "Fresh User")
        self.assertEqual(state["user"]["email"], "user@example.com")
        self.assertIn("profiles", supabase.queried_tables)
        self.assertNotIn("organization_members", supabase.queried_tables)

    def test_valid_member_requires_active_membership_and_organization(self):
        state = session_state(role="employee")
        supabase = FakeSupabase(tables_for(role="employee"))

        with patch("src.auth.st.session_state", state):
            self.assertTrue(validate_session(supabase))

        self.assertIn("organization_members", supabase.queried_tables)
        self.assertIn("organizations", supabase.queried_tables)

    def test_member_session_fetches_all_memberships_and_organizations(self):
        tables = tables_for(role="employee")
        organization_count = 1205
        tables["organization_members"] = [
            {
                "user_id": USER_ID,
                "organization_id": index,
                "role": "employee",
                "is_active": True,
            }
            for index in range(1, organization_count + 1)
        ]
        tables["organizations"] = [
            {"id": index, "is_active": True}
            for index in range(1, organization_count + 1)
        ]
        supabase = FakeSupabase(tables)
        state = session_state(role="employee")

        with patch("src.auth.st.session_state", state):
            self.assertTrue(validate_session(supabase))

        self.assertEqual(
            supabase.queries["organization_members"][0].ranges,
            [(0, 999), (1000, 1999)],
        )
        self.assertEqual(
            supabase.queries["organizations"][0].ranges,
            [(0, 999), (1000, 1999)],
        )
        self.assertIn("user_supermarket_access", supabase.queried_tables)

    def test_member_session_fetches_all_assigned_branches(self):
        tables = tables_for(role="employee")
        branch_count = 1205
        tables["user_supermarket_access"] = [
            {
                "user_id": USER_ID,
                "supermarket_id": index,
                "is_active": True,
            }
            for index in range(1, branch_count + 1)
        ]
        tables["Supermarkets"] = [
            {
                "id": index,
                "organization_id": 6,
                "is_active": True,
            }
            for index in range(1, branch_count + 1)
        ]
        supabase = FakeSupabase(tables)
        state = session_state(role="employee")

        with patch("src.auth.st.session_state", state):
            self.assertTrue(validate_session(supabase))

        self.assertEqual(
            supabase.queries["user_supermarket_access"][0].ranges,
            [(0, 999), (1000, 1999)],
        )
        self.assertEqual(
            supabase.queries["Supermarkets"][0].ranges,
            [(0, 999), (1000, 1999)],
        )

    def test_changed_authenticated_user_is_rejected_and_signed_out(self):
        state = session_state()
        supabase = FakeSupabase(tables_for(), user_id="different-user")

        with patch("src.auth.st.session_state", state):
            self.assertFalse(validate_session(supabase))

        self.assertTrue(supabase.auth.signed_out)
        self.assertNotIn("user", state)
        self.assertNotIn("profile", state)

    def test_inactive_profile_is_rejected_and_signed_out(self):
        state = session_state()
        supabase = FakeSupabase(tables_for(active=False))

        with patch("src.auth.st.session_state", state):
            self.assertFalse(validate_session(supabase))

        self.assertTrue(supabase.auth.signed_out)
        self.assertNotIn("profile", state)

    def test_member_without_active_membership_is_rejected(self):
        state = session_state(role="employee")
        supabase = FakeSupabase(
            tables_for(role="employee", membership=False)
        )

        with patch("src.auth.st.session_state", state):
            self.assertFalse(validate_session(supabase))

        self.assertTrue(supabase.auth.signed_out)

    def test_member_of_inactive_organization_is_rejected(self):
        state = session_state(role="employee")
        supabase = FakeSupabase(
            tables_for(role="employee", org_active=False)
        )

        with patch("src.auth.st.session_state", state):
            self.assertFalse(validate_session(supabase))

        self.assertTrue(supabase.auth.signed_out)

    def test_owner_does_not_require_individual_branch_assignment(self):
        state = session_state(role="owner")
        tables = tables_for(role="owner")
        tables["user_supermarket_access"] = []
        supabase = FakeSupabase(tables)

        with patch("src.auth.st.session_state", state):
            self.assertTrue(validate_session(supabase))

        self.assertNotIn("user_supermarket_access", supabase.queried_tables)

    def test_global_profile_role_may_differ_from_tenant_owner_role(self):
        state = session_state(role="manager")
        tables = tables_for(role="manager")
        tables["organization_members"][0]["role"] = "owner"
        supabase = FakeSupabase(tables)

        with patch("src.auth.st.session_state", state):
            self.assertTrue(validate_session(supabase))

        self.assertFalse(supabase.auth.signed_out)
        self.assertNotIn("user_supermarket_access", supabase.queried_tables)

    def test_user_can_hold_different_roles_in_multiple_organizations(self):
        state = session_state(role="employee")
        tables = tables_for(role="employee")
        tables["organization_members"] = [
            {"user_id": USER_ID, "organization_id": 6, "role": "owner", "is_active": True},
            {"user_id": USER_ID, "organization_id": 7, "role": "analyst", "is_active": True},
        ]
        tables["organizations"] = [
            {"id": 6, "is_active": True},
            {"id": 7, "is_active": True},
        ]
        tables["Supermarkets"] = [
            {"id": 60, "organization_id": 6, "is_active": True},
            {"id": 70, "organization_id": 7, "is_active": True},
        ]
        tables["user_supermarket_access"] = [
            {"user_id": USER_ID, "supermarket_id": 60, "is_active": True},
            {"user_id": USER_ID, "supermarket_id": 70, "is_active": True},
        ]
        supabase = FakeSupabase(tables)

        with patch("src.auth.st.session_state", state):
            self.assertTrue(validate_session(supabase))

        self.assertFalse(supabase.auth.signed_out)

    def test_operational_member_without_active_branch_is_rejected(self):
        state = session_state(role="employee")
        tables = tables_for(role="employee")
        tables["user_supermarket_access"] = []
        supabase = FakeSupabase(tables)

        with patch("src.auth.st.session_state", state):
            self.assertFalse(validate_session(supabase))

        self.assertTrue(supabase.auth.signed_out)

    def test_operational_member_with_only_inactive_branch_is_rejected(self):
        state = session_state(role="employee")
        tables = tables_for(role="employee")
        tables["Supermarkets"][0]["is_active"] = False
        supabase = FakeSupabase(tables)

        with patch("src.auth.st.session_state", state):
            self.assertFalse(validate_session(supabase))

        self.assertTrue(supabase.auth.signed_out)

    def test_authentication_error_fails_closed(self):
        state = session_state()
        supabase = FakeSupabase(tables_for(), auth_raises=True)

        with patch("src.auth.st.session_state", state):
            self.assertFalse(validate_session(supabase))

        self.assertTrue(supabase.auth.signed_out)
        self.assertNotIn("user", state)
        self.assertNotIn("profile", state)

    def test_missing_streamlit_identity_is_rejected_without_supabase_call(self):
        state = {"profile": {"id": USER_ID}}
        supabase = FakeSupabase(tables_for())

        with patch("src.auth.st.session_state", state):
            self.assertFalse(validate_session(supabase))

        self.assertEqual(supabase.queried_tables, [])
        self.assertFalse(supabase.auth.signed_out)

    def test_session_clear_removes_cached_service_role_client(self):
        from src.auth import _clear_auth_state

        state = {
            **session_state(),
            "supabase_admin_client": object(),
            "supabase_client": object(),
        }
        with patch("src.auth.st.session_state", state):
            _clear_auth_state()

        self.assertNotIn("supabase_admin_client", state)
        self.assertNotIn("profile", state)
        self.assertNotIn("user", state)
        self.assertIn("supabase_client", state)


if __name__ == "__main__":
    unittest.main()
