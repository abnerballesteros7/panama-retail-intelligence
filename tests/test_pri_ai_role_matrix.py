"""Role-matrix tests for PRI AI authorization.

Offline only: no Supabase credentials, network access, or Gemini API required.
"""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from src.pri_ai import _obtener_contexto_autorizado
from src.pri_ai_core.context import build_pri_ai_context, get_context_summary
from src.pri_ai_core.security import (
    AuthorizationError,
    get_current_principal,
    has_permission,
    require_super_admin,
)
from src.pri_ai_core import tools
from src.pri_ai_core.tools import get_tool_definitions


USER_ID = "role-matrix-user"
ORG_ROLE_CASES = (
    ("owner", 60, ["branches.manage", "organization.manage", "sales.read"]),
    ("manager", 61, ["inventory.read", "sales.read"]),
    ("analyst", 62, ["sales.read"]),
    ("employee", 63, ["inventory.read"]),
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
        if self.end is not None:
            rows = rows[self.start:self.end + 1]
        return FakeResponse(rows)


class FakeSupabase:
    def __init__(self, platform_role="employee", organization_role=None,
                 role_id=None, permissions=None):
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
            "user_supermarket_access": [],
        }
        if organization_role is not None:
            assigned = list(permissions or [])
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
            if organization_role != "owner":
                self.tables["user_supermarket_access"] = [{
                    "user_id": USER_ID,
                    "supermarket_id": 11,
                    "is_active": True,
                }]
            self.tables["role_permissions"] = [
                {"role_id": role_id, "permission_id": index}
                for index, _key in enumerate(assigned, start=1)
            ]
            self.tables["permissions"] = [
                {"id": index, "permission_key": key}
                for index, key in enumerate(assigned, start=1)
            ]

    def table(self, name):
        return FakeQuery(self.tables.get(name, []))


class PriAIRoleMatrixTests(unittest.TestCase):
    def test_super_admin_receives_global_scope_without_membership(self):
        principal = get_current_principal(
            FakeSupabase(platform_role="super_admin")
        )
        self.assertTrue(principal["is_super_admin"])
        self.assertEqual(principal["organization_roles"], [])
        self.assertEqual(
            [item["id"] for item in principal["organizations"]], [6]
        )
        self.assertEqual(
            [item["id"] for item in principal["branches"]], [11]
        )
        require_super_admin(principal)

    def test_super_admin_scope_reads_all_pages_of_organizations_and_branches(self):
        supabase = FakeSupabase(platform_role="super_admin")
        supabase.tables["organizations"] = [
            {"id": index, "name": f"Org {index}", "is_active": True}
            for index in range(1, 2051)
        ]
        supabase.tables["Supermarkets"] = [
            {
                "id": index,
                "name": f"Branch {index}",
                "organization_id": ((index - 1) % 2050) + 1,
                "is_active": True,
            }
            for index in range(1, 2101)
        ]

        principal = get_current_principal(supabase)

        self.assertEqual(len(principal["organizations"]), 2050)
        self.assertEqual(len(principal["branches"]), 2100)
        self.assertEqual(principal["organizations"][0]["id"], 1)
        self.assertEqual(principal["organizations"][-1]["id"], 2050)
        self.assertEqual(principal["branches"][0]["id"], 1)
        self.assertEqual(principal["branches"][-1]["id"], 2100)

    def test_owner_scope_reads_all_pages_of_active_branches(self):
        supabase = FakeSupabase(
            organization_role="owner",
            role_id=60,
            permissions=["sales.read"],
        )
        supabase.tables["Supermarkets"] = [
            {
                "id": index,
                "name": f"Branch {index}",
                "organization_id": 6,
                "is_active": True,
            }
            for index in range(1, 2051)
        ]

        principal = get_current_principal(supabase)

        self.assertEqual(len(principal["branches"]), 2050)
        self.assertEqual(principal["branches"][0]["id"], 1)
        self.assertEqual(principal["branches"][-1]["id"], 2050)

    def test_each_organization_role_receives_only_its_assigned_permissions(self):
        for role_slug, role_id, assigned in ORG_ROLE_CASES:
            with self.subTest(role=role_slug):
                principal = get_current_principal(FakeSupabase(
                    organization_role=role_slug,
                    role_id=role_id,
                    permissions=assigned,
                ))
                self.assertFalse(principal["is_super_admin"])
                self.assertEqual(principal["platform_role"], "employee")
                self.assertEqual(
                    principal["organization_roles"],
                    [{
                        "organization_id": 6,
                        "organization_name": "Organization A",
                        "role_id": role_id,
                        "role_name": role_slug.title(),
                        "role_slug": role_slug,
                    }],
                )
                organization_scoped = {
                    "organization.manage", "branches.manage", "roles.manage"
                }
                expected_branch_permissions = sorted(
                    set(assigned) - organization_scoped
                )
                expected_organization_permissions = sorted(
                    set(assigned).intersection(organization_scoped)
                )
                self.assertEqual(
                    principal["permissions_by_branch"]["11"],
                    expected_branch_permissions,
                )
                self.assertEqual(
                    principal["permissions_by_organization"]["6"],
                    expected_organization_permissions,
                )
                for permission in assigned:
                    if permission in organization_scoped:
                        self.assertTrue(has_permission(
                            principal, permission, organization_id=6
                        ))
                    else:
                        self.assertTrue(has_permission(
                            principal, permission, branch_id=11
                        ))
                self.assertFalse(has_permission(
                    principal, "unassigned.permission", branch_id=11
                ))
                if "organization.manage" in assigned:
                    self.assertTrue(has_permission(
                        principal, "organization.manage", organization_id=6
                    ))
                else:
                    self.assertFalse(has_permission(
                        principal, "organization.manage", organization_id=6
                    ))
                self.assertFalse(has_permission(
                    principal, "organization.manage", branch_id=11
                ))
                self.assertFalse(has_permission(
                    principal, "branches.manage", branch_id=11
                ))
                self.assertFalse(has_permission(
                    principal, assigned[0], branch_id=999
                ))
                with self.assertRaises(AuthorizationError):
                    require_super_admin(principal)

    def test_operational_roles_do_not_receive_unassigned_branches(self):
        supabase = FakeSupabase(
            organization_role="manager",
            role_id=61,
            permissions=["sales.read"],
        )
        supabase.tables["Supermarkets"].append({
            "id": 12,
            "name": "Unassigned Branch",
            "organization_id": 6,
            "is_active": True,
        })

        principal = get_current_principal(supabase)

        self.assertEqual(
            [branch["id"] for branch in principal["branches"]],
            [11],
        )
        self.assertTrue(has_permission(
            principal, "sales.read", branch_id=11
        ))
        self.assertFalse(has_permission(
            principal, "sales.read", branch_id=12
        ))

    def test_owner_receives_all_active_branches_in_its_organization(self):
        supabase = FakeSupabase(
            organization_role="owner",
            role_id=60,
            permissions=["sales.read"],
        )
        supabase.tables["Supermarkets"].append({
            "id": 12,
            "name": "Branch B",
            "organization_id": 6,
            "is_active": True,
        })

        principal = get_current_principal(supabase)

        self.assertEqual(
            [branch["id"] for branch in principal["branches"]],
            [11, 12],
        )

    def test_context_preserves_each_roles_effective_permission_set(self):
        for role_slug, role_id, assigned in ORG_ROLE_CASES:
            with self.subTest(role=role_slug):
                principal = get_current_principal(FakeSupabase(
                    organization_role=role_slug,
                    role_id=role_id,
                    permissions=assigned,
                ))
                context = build_pri_ai_context(principal)
                self.assertEqual(context["access"]["scope"], "organization")
                self.assertEqual(
                    context["identity"]["platform_role"], "employee"
                )
                self.assertEqual(
                    context["identity"]["organization_roles"][0]["role_slug"],
                    role_slug,
                )
                self.assertEqual(
                    context["organization_roles"][0]["role_slug"], role_slug
                )
                self.assertEqual(
                    context["permissions"]["by_organization"]["6"],
                    sorted(
                        set(assigned).intersection({
                            "organization.manage", "branches.manage", "roles.manage"
                        })
                    ),
                )
                self.assertEqual(
                    context["permissions"]["by_branch"]["11"],
                    sorted(
                        set(assigned) - {
                            "organization.manage", "branches.manage", "roles.manage"
                        }
                    ),
                )
                self.assertEqual(
                    context["permissions"]["available_keys"],
                    sorted(assigned),
                )
                summary = get_context_summary(context)
                self.assertIn(
                    f"Organization A: {role_slug.title()}", summary
                )

    def test_visual_context_exposes_the_verified_organization_role(self):
        principal = get_current_principal(FakeSupabase(
            organization_role="manager",
            role_id=61,
            permissions=["sales.read"],
        ))
        with patch("src.pri_ai.get_current_principal", return_value=principal):
            visual_context = _obtener_contexto_autorizado(object())

        self.assertEqual(visual_context["platform_role"], "employee")
        self.assertEqual(
            visual_context["organization_roles"][0]["role_slug"], "manager"
        )
        self.assertEqual(
            visual_context["permissions_by_branch"]["11"], ["sales.read"]
        )

    def test_sales_tool_visibility_depends_on_sales_read_grant(self):
        for role_slug, role_id, assigned in ORG_ROLE_CASES:
            with self.subTest(role=role_slug):
                principal = get_current_principal(FakeSupabase(
                    organization_role=role_slug,
                    role_id=role_id,
                    permissions=assigned,
                ))
                names = {
                    item["function"]["name"]
                    for item in get_tool_definitions(principal)
                }
                if "sales.read" in assigned:
                    self.assertIn("get_sales_summary", names)
                else:
                    self.assertNotIn("get_sales_summary", names)

    def test_multiple_organizations_keep_their_own_role_assignments(self):
        supabase = FakeSupabase(
            organization_role="owner",
            role_id=60,
            permissions=["organization.manage"],
        )
        supabase.tables["organizations"].append({
            "id": 7, "name": "Organization B", "is_active": True,
        })
        supabase.tables["organization_members"].append({
            "organization_id": 7,
            "role_id": 61,
            "user_id": USER_ID,
            "is_active": True,
        })
        supabase.tables["user_supermarket_access"].append({
            "user_id": USER_ID,
            "supermarket_id": 12,
            "is_active": True,
        })
        supabase.tables["roles"].append({
            "id": 61,
            "organization_id": 7,
            "name": "Analyst",
            "slug": "analyst",
        })
        supabase.tables["role_permissions"].append({
            "role_id": 61, "permission_id": 2,
        })
        supabase.tables["permissions"].append({
            "id": 2, "permission_key": "reports.read",
        })
        supabase.tables["Supermarkets"].append({
            "id": 12,
            "name": "Branch B",
            "organization_id": 7,
            "is_active": True,
        })

        principal = get_current_principal(supabase)
        roles = {
            item["organization_id"]: item["role_slug"]
            for item in principal["organization_roles"]
        }
        self.assertEqual(roles, {6: "owner", 7: "analyst"})
        self.assertEqual(
            principal["permissions_by_branch"]["11"],
            [],
        )
        self.assertEqual(
            principal["permissions_by_organization"]["6"],
            ["organization.manage"],
        )
        self.assertEqual(
            principal["permissions_by_branch"]["12"],
            ["reports.read"],
        )

        context = build_pri_ai_context(principal)
        self.assertEqual(
            {
                item["organization_id"]: item["role_slug"]
                for item in context["identity"]["organization_roles"]
            },
            {6: "owner", 7: "analyst"},
        )

    def test_tools_report_verified_organization_role_and_permissions(self):
        principal = get_current_principal(FakeSupabase(
            organization_role="owner",
            role_id=60,
            permissions=["organization.manage", "sales.read"],
        ))
        with patch(
            "src.pri_ai_core.tools.get_current_principal",
            return_value=principal,
        ):
            access = tools.execute_tool(object(), "get_access_summary", {})
            permissions = tools.execute_tool(object(), "get_my_permissions", {})

        expected_roles = [{
            "organization_id": 6,
            "organization_name": "Organization A",
            "role_id": 60,
            "role_name": "Owner",
            "role_slug": "owner",
        }]
        self.assertEqual(access["result"]["organization_roles"], expected_roles)
        self.assertEqual(
            permissions["result"]["organization_roles"], expected_roles
        )
        self.assertEqual(
            access["execution_scope"]["organization_roles"], expected_roles
        )

    def test_super_admin_tools_include_global_scope_and_sales_access(self):
        principal = get_current_principal(
            FakeSupabase(platform_role="super_admin")
        )
        names = {
            item["function"]["name"]
            for item in get_tool_definitions(principal)
        }
        self.assertIn("list_accessible_organizations", names)
        self.assertIn("list_accessible_branches", names)
        self.assertIn("get_sales_summary", names)


if __name__ == "__main__":
    unittest.main()
