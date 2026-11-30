"""Role-matrix tests for PRI AI authorization.

Offline only: no Supabase credentials, network access, or Gemini API required.
"""
import unittest
from types import SimpleNamespace

from src.pri_ai_core.context import build_pri_ai_context
from src.pri_ai_core.security import (
    AuthorizationError,
    get_current_principal,
    has_permission,
    require_super_admin,
)
from src.pri_ai_core.tools import get_tool_definitions


USER_ID = "role-matrix-user"
ROLE_CASES = (
    ("super_admin", "super_admin", None),
    ("owner", "owner", 60),
    ("manager", "manager", 61),
    ("analyst", "analyst", 62),
    ("employee", "employee", 63),
)


class FakeResponse:
    def __init__(self, data):
        self.data = data


class FakeAuth:
    def get_user(self):
        return SimpleNamespace(
            user=SimpleNamespace(id=USER_ID, email="roles@example.com")
        )


class FakeQuery:
    def __init__(self, rows):
        self.rows = rows
        self.filters = []
        self.single_row = False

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

    def single(self):
        self.single_row = True
        return self

    def execute(self):
        rows = list(self.rows)
        for kind, column, value in self.filters:
            if kind == "eq":
                rows = [row for row in rows if row.get(column) == value]
            else:
                rows = [row for row in rows if row.get(column) in value]
        if self.single_row:
            return FakeResponse(rows[0] if len(rows) == 1 else None)
        return FakeResponse(rows)


class FakeSupabase:
    def __init__(self, platform_role, organization_role=None, role_id=None):
        self.auth = FakeAuth()
        self.tables = {
            "profiles": [{
                "id": USER_ID,
                "full_name": "Role Matrix User",
                "role": platform_role,
                "is_active": True,
            }],
            "organization_members": [],
            "organizations": [{
                "id": 6,
                "name": "Organization A",
                "is_active": True,
            }],
            "roles": [],
            "Supermarkets": [{
                "id": 11,
                "name": "Branch A",
                "organization_id": 6,
                "is_active": True,
            }],
            "role_permissions": [],
            "permissions": [],
        }
        if organization_role is not None:
            self.tables["organization_members"] = [{
                "organization_id": 6,
                "role_id": role_id,
                "user_id": USER_ID,
                "is_active": True,
            }]
            self.tables["roles"] = [{
                "id": role_id,
                "organization_id": 6,
                "name": organization_role.title(),
                "slug": organization_role,
            }]
            self.tables["role_permissions"] = [{
                "role_id": role_id,
                "permission_id": 1,
            }]
            self.tables["permissions"] = [{
                "id": 1,
                "permission_key": "sales.read",
            }]

    def table(self, name):
        return FakeQuery(self.tables.get(name, []))


class PriAIRoleMatrixTests(unittest.TestCase):
    def test_all_five_roles_resolve_to_the_expected_identity_and_label(self):
        for profile_role, org_role, role_id in ROLE_CASES:
            with self.subTest(role=profile_role):
                supabase = FakeSupabase(
                    profile_role,
                    None if profile_role == "super_admin" else org_role,
                    role_id,
                )
                principal = get_current_principal(supabase)

                self.assertEqual(principal["platform_role"], profile_role)
                self.assertEqual(principal["role_label"], profile_role.replace(
                    "_", " "
                ).title())
                self.assertEqual(
                    principal["is_super_admin"],
                    profile_role == "super_admin",
                )

                if profile_role == "super_admin":
                    self.assertEqual(
                        [item["id"] for item in principal["organizations"]],
                        [6],
                    )
                    self.assertEqual(
                        [item["id"] for item in principal["branches"]],
                        [11],
                    )
                else:
                    self.assertEqual(
                        principal["permissions_by_branch"]["11"],
                        ["sales.read"],
                    )

    def test_each_organization_role_receives_only_its_assigned_permissions(self):
        for profile_role, org_role, role_id in ROLE_CASES[1:]:
            with self.subTest(role=org_role):
                principal = get_current_principal(
                    FakeSupabase(profile_role, org_role, role_id)
                )
                self.assertTrue(has_permission(
                    principal, "sales.read", branch_id=11
                ))
                self.assertFalse(has_permission(
                    principal, "inventory.read", branch_id=11
                ))
                self.assertFalse(has_permission(
                    principal, "sales.read", branch_id=999
                ))

    def test_context_preserves_role_identity_scope_and_effective_permissions(self):
        for profile_role, org_role, role_id in ROLE_CASES:
            with self.subTest(role=profile_role):
                principal = get_current_principal(FakeSupabase(
                    profile_role,
                    None if profile_role == "super_admin" else org_role,
                    role_id,
                ))
                context = build_pri_ai_context(principal)

                self.assertEqual(
                    context["identity"]["platform_role"], profile_role
                )
                self.assertEqual(
                    context["identity"]["role_label"],
                    profile_role.replace("_", " ").title(),
                )
                if profile_role == "super_admin":
                    self.assertEqual(context["access"]["scope"], "global")
                else:
                    self.assertEqual(
                        context["access"]["scope"], "organization"
                    )
                    self.assertEqual(
                        context["permissions"]["by_branch"]["11"],
                        ["sales.read"],
                    )

    def test_super_admin_guard_is_exclusive_to_super_admin(self):
        for profile_role, org_role, role_id in ROLE_CASES:
            with self.subTest(role=profile_role):
                principal = get_current_principal(FakeSupabase(
                    profile_role,
                    None if profile_role == "super_admin" else org_role,
                    role_id,
                ))
                if profile_role == "super_admin":
                    require_super_admin(principal)
                else:
                    with self.assertRaises(AuthorizationError):
                        require_super_admin(principal)

    def test_sales_tool_visibility_tracks_effective_permission_for_all_roles(self):
        for profile_role, org_role, role_id in ROLE_CASES:
            with self.subTest(role=profile_role):
                principal = get_current_principal(FakeSupabase(
                    profile_role,
                    None if profile_role == "super_admin" else org_role,
                    role_id,
                ))
                names = {
                    item["function"]["name"]
                    for item in get_tool_definitions(principal)
                }
                self.assertIn("get_sales_summary", names)


if __name__ == "__main__":
    unittest.main()
