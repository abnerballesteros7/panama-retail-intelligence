"""Offline security tests for the PRI AI tools engine.

Run with: python -m unittest discover -s tests -v
These tests do not call Gemini or require live Supabase credentials.
"""
import unittest
from unittest.mock import patch

from src.pri_ai_core import tools


class FakeResponse:
    def __init__(self, data):
        self.data = data


class FakeQuery:
    def __init__(self, rows):
        self.rows = rows
        self.filters = []
        self.selected = None

    def select(self, columns):
        self.selected = columns
        return self

    def eq(self, column, value):
        self.filters.append(("eq", column, value))
        return self

    def gte(self, column, value):
        self.filters.append(("gte", column, value))
        return self

    def lte(self, column, value):
        self.filters.append(("lte", column, value))
        return self

    def order(self, column):
        self.filters.append(("order", column))
        return self

    def limit(self, value):
        self.filters.append(("limit", value))
        return self

    def in_(self, column, values):
        self.filters.append(("in", column, values))
        return self

    def execute(self):
        return FakeResponse(self.rows)


class FakeSupabase:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.query = FakeQuery(self.rows)
        self.tables = []

    def table(self, name):
        self.tables.append(name)
        return self.query


def principal(*, sales_read=False, super_admin=False):
    permissions = ["sales.read"] if sales_read else []
    return {
        "user_id": "test-user",
        "platform_role": "super_admin" if super_admin else "employee",
        "is_super_admin": super_admin,
        "organizations": [
            {"id": 6, "name": "Organización A", "is_active": True},
        ],
        "branches": [
            {
                "id": 11,
                "name": "Sucursal A",
                "organization_id": 6,
                "is_active": True,
            },
        ],
        "permissions_by_branch": {"11": permissions},
        "permissions_by_organization": {},
    }


class PriAIToolsSecurityTests(unittest.TestCase):
    def run_tool(self, supabase, name, arguments, current_principal):
        with patch.object(
            tools, "get_current_principal", return_value=current_principal
        ):
            return tools.execute_tool(supabase, name, arguments)

    def test_unknown_tool_is_rejected(self):
        with self.assertRaises(tools.ToolExecutionError):
            self.run_tool(FakeSupabase(), "delete_everything", {}, principal())

    def test_unknown_arguments_are_rejected(self):
        with self.assertRaises(tools.ToolExecutionError):
            self.run_tool(
                FakeSupabase(),
                "list_accessible_organizations",
                {"include_private": True},
                principal(),
            )

    def test_branch_outside_scope_is_rejected(self):
        with self.assertRaises(tools.AuthorizationError):
            self.run_tool(
                FakeSupabase(),
                "get_branch_permissions",
                {"branch_id": 999},
                principal(),
            )

    def test_role_permissions_outside_scope_are_rejected_before_query(self):
        supabase = FakeSupabase()
        with self.assertRaises(tools.AuthorizationError):
            self.run_tool(
                supabase,
                "get_role_permissions",
                {"role_slug": "owner", "organization_id": 999},
                principal(),
            )
        self.assertEqual(supabase.tables, [])

    def test_sales_query_requires_exact_branch_permission(self):
        with self.assertRaises(tools.AuthorizationError):
            self.run_tool(
                FakeSupabase(),
                "get_sales_summary",
                {
                    "branch_id": 11,
                    "start_date": "2026-11-01",
                    "end_date": "2026-11-07",
                },
                principal(sales_read=False),
            )

    def test_sales_query_is_scoped_and_aggregated(self):
        supabase = FakeSupabase([
            {
                "sale_date": "2026-11-01",
                "quantity_sold": 3,
                "total_amount": 10.50,
            },
            {
                "sale_date": "2026-11-01",
                "quantity_sold": 2,
                "total_amount": 7.25,
            },
            {
                "sale_date": "2026-11-02",
                "quantity_sold": 1,
                "total_amount": 4.00,
            },
        ])
        result = self.run_tool(
            supabase,
            "get_sales_summary",
            {
                "branch_id": 11,
                "start_date": "2026-11-01",
                "end_date": "2026-11-02",
            },
            principal(sales_read=True),
        )

        summary = result["result"]
        self.assertEqual(result["ok"], True)
        self.assertEqual(summary["branch"]["id"], 11)
        self.assertEqual(summary["records_count"], 3)
        self.assertEqual(summary["units_sold"], 6.0)
        self.assertEqual(summary["sales_amount"], 21.75)
        self.assertTrue(summary["read_only"])
        self.assertIn(("eq", "supermarket_id", 11), supabase.query.filters)
        self.assertIn(("gte", "sale_date", "2026-11-01"), supabase.query.filters)
        self.assertIn(("lte", "sale_date", "2026-11-02"), supabase.query.filters)

    def test_sales_period_over_366_days_is_rejected(self):
        with self.assertRaises(tools.ToolExecutionError):
            self.run_tool(
                FakeSupabase(),
                "get_sales_summary",
                {
                    "branch_id": 11,
                    "start_date": "2025-01-01",
                    "end_date": "2026-01-02",
                },
                principal(sales_read=True),
            )

    def test_sales_tool_is_not_offered_without_sales_permission(self):
        definitions = tools.get_tool_definitions(principal(sales_read=False))
        names = {item["function"]["name"] for item in definitions}
        self.assertNotIn("get_sales_summary", names)

    def test_sales_tool_is_offered_with_sales_permission(self):
        definitions = tools.get_tool_definitions(principal(sales_read=True))
        names = {item["function"]["name"] for item in definitions}
        self.assertIn("get_sales_summary", names)

    def test_engine_has_no_write_tools_or_arbitrary_sql(self):
        status = tools.get_tools_engine_status()
        self.assertEqual(status["database_write_tools"], 0)
        self.assertFalse(status["arbitrary_sql_enabled"])
        self.assertEqual(status["registered_tool_count"], 7)


if __name__ == "__main__":
    unittest.main()
