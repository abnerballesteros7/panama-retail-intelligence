"""Offline tests for the PRI AI Security Engine.

Run with: python -m unittest discover -s tests -v
No live Supabase project or credentials are required.
"""
import unittest
from types import SimpleNamespace

from src.pri_ai_core.security import AuthorizationError, get_current_principal


USER_ID = "user-123"


class FakeResponse:
    def __init__(self, data):
        self.data = data


class FakeAuth:
    def __init__(self, user=USER_ID, raises=False):
        self.user = user
        self.raises = raises

    def get_user(self):
        if self.raises:
            raise RuntimeError("expired session")
        auth_user = (
            SimpleNamespace(id=self.user, email="user@example.com")
            if self.user else None
        )
        return SimpleNamespace(user=auth_user)


class FakeQuery:
    def __init__(self, rows):
        self.rows = rows
        self.filters = []
        self.is_single = False
        self.start = 0
        self.end = None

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
        return self

    def single(self):
        self.is_single = True
        return self

    def execute(self):
        rows = list(self.rows)
        for kind, column, value in self.filters:
            if kind == "eq":
                rows = [row for row in rows if row.get(column) == value]
            elif kind == "in":
                rows = [row for row in rows if row.get(column) in value]
        if self.is_single:
            return FakeResponse(rows[0] if len(rows) == 1 else None)
        if self.end is not None:
            rows = rows[self.start:self.end + 1]
        return FakeResponse(rows)


class FakeSupabase:
    def __init__(self, tables=None, user=USER_ID, auth_raises=False):
        self.tables_data = tables or {}
        self.auth = FakeAuth(user=user, raises=auth_raises)
        self.queried_tables = []

    def table(self, name):
        self.queried_tables.append(name)
        return FakeQuery(self.tables_data.get(name, []))


def base_tables():
    return {
        "profiles": [{
            "id": USER_ID,
            "full_name": "Test User",
            "role": "employee",
            "is_active": True,
        }],
        "organization_members": [{
            "organization_id": 6,
            "role_id": 60,
            "user_id": USER_ID,
            "is_active": True,
        }],
        "organizations": [{
            "id": 6, "name": "Organization A", "is_active": True,
        }],
        "roles": [{
            "id": 60, "organization_id": 6,
            "name": "Employee", "slug": "employee",
        }],
        "Supermarkets": [{
            "id": 11, "name": "Branch A",
            "organization_id": 6, "is_active": True,
        }],
        "user_supermarket_access": [{
            "user_id": USER_ID,
            "supermarket_id": 11,
            "is_active": True,
        }],
        "role_permissions": [{
            "role_id": 60, "permission_id": 1,
        }],
        "permissions": [{
            "id": 1, "permission_key": "sales.read",
        }],
    }


class PriAISecurityEngineTests(unittest.TestCase):
    def test_missing_authenticated_user_is_rejected(self):
        supabase = FakeSupabase(user=None)
        with self.assertRaises(AuthorizationError):
            get_current_principal(supabase)
        self.assertEqual(supabase.queried_tables, [])

    def test_authentication_exception_is_rejected(self):
        supabase = FakeSupabase(auth_raises=True)
        with self.assertRaises(AuthorizationError):
            get_current_principal(supabase)
        self.assertEqual(supabase.queried_tables, [])

    def test_inactive_profile_is_rejected(self):
        tables = base_tables()
        tables["profiles"][0]["is_active"] = False
        with self.assertRaises(AuthorizationError):
            get_current_principal(FakeSupabase(tables))
        
    def test_unknown_platform_role_is_rejected(self):
        tables = base_tables()
        tables["profiles"][0]["role"] = "platform_admin"
        with self.assertRaises(AuthorizationError):
            get_current_principal(FakeSupabase(tables))

    def test_user_without_active_membership_is_rejected(self):
        tables = base_tables()
        tables["organization_members"] = []
        with self.assertRaises(AuthorizationError):
            get_current_principal(FakeSupabase(tables))

    def test_incomplete_membership_is_rejected(self):
        tables = base_tables()
        tables["organization_members"][0]["role_id"] = None
        with self.assertRaises(AuthorizationError):
            get_current_principal(FakeSupabase(tables))

    def test_membership_role_from_another_organization_is_rejected(self):
        tables = base_tables()
        tables["roles"][0]["organization_id"] = 999
        with self.assertRaises(AuthorizationError):
            get_current_principal(FakeSupabase(tables))

    def test_inactive_organization_is_rejected_when_no_active_membership_remains(self):
        tables = base_tables()
        tables["organizations"][0]["is_active"] = False
        with self.assertRaises(AuthorizationError):
            get_current_principal(FakeSupabase(tables))

    def test_valid_user_receives_only_active_authorized_scope(self):
        tables = base_tables()
        tables["organizations"].append({
            "id": 7, "name": "Inactive Organization", "is_active": False,
        })
        tables["Supermarkets"].append({
            "id": 12, "name": "Inactive Branch",
            "organization_id": 6, "is_active": False,
        })

        principal = get_current_principal(FakeSupabase(tables))

        self.assertEqual(principal["user_id"], USER_ID)
        self.assertEqual(principal["platform_role"], "employee")
        self.assertEqual([org["id"] for org in principal["organizations"]], [6])
        self.assertEqual([branch["id"] for branch in principal["branches"]], [11])
        self.assertEqual(principal["permissions_by_branch"]["11"], ["sales.read"])
        self.assertFalse(principal["is_super_admin"])


if __name__ == "__main__":
    unittest.main()
