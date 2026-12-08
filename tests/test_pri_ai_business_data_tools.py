"""Read-only business-data tools for PRI AI: inventory, products and prices."""
import unittest
from unittest.mock import MagicMock, patch

from src.pri_ai_core import tools


def principal(permissions):
    return {
        "user_id": "test-user",
        "platform_role": "employee",
        "is_super_admin": False,
        "organizations": [{"id": 11, "name": "Grupo David", "is_active": True}],
        "branches": [{"id": 17, "name": "Super Carnes", "organization_id": 11, "is_active": True}],
        "permissions_by_branch": {"17": permissions},
        "permissions_by_organization": {},
    }


class BusinessDataToolsTests(unittest.TestCase):
    def run_tool(self, name, args, current, supabase=None):
        with patch.object(tools, "get_current_principal", return_value=current):
            return tools.execute_tool(supabase or MagicMock(), name, args)

    def test_tool_definitions_follow_each_branch_permission(self):
        cases = [
            ("inventory.read", "get_branch_inventory"),
            ("products.read", "search_branch_products"),
            ("prices.read", "get_product_price_history"),
        ]
        for permission, tool_name in cases:
            with self.subTest(permission=permission):
                allowed = {item["function"]["name"] for item in tools.get_tool_definitions(principal([permission]))}
                denied = {item["function"]["name"] for item in tools.get_tool_definitions(principal([]))}
                self.assertIn(tool_name, allowed)
                self.assertNotIn(tool_name, denied)

    def test_inventory_query_is_branch_scoped_and_marks_low_stock(self):
        inventory_rows = [
            {"id": 1, "supermarket_id": 17, "product_id": 101, "stock_quantity": "2", "minimum_stock": "5", "updated_at": "2026-12-08T00:00:00Z"},
            {"id": 2, "supermarket_id": 17, "product_id": 102, "stock_quantity": "20", "minimum_stock": "5", "updated_at": "2026-12-08T00:00:00Z"},
        ]
        product_rows = [
            {"id": 101, "name": "Arroz", "sku": "AR-1", "brand": "Demo", "category": "Abarrotes", "unit": "kg"},
            {"id": 102, "name": "Azúcar", "sku": "AZ-1", "brand": "Demo", "category": "Abarrotes", "unit": "kg"},
        ]
        with patch.object(tools, "fetch_all_pages", side_effect=[inventory_rows, product_rows]) as fetch:
            result = self.run_tool(
                "get_branch_inventory",
                {"branch_id": 17, "low_stock_only": True},
                principal(["inventory.read"]),
            )
        summary = result["result"]
        self.assertEqual(summary["branch"]["id"], 17)
        self.assertEqual(summary["records_count"], 1)
        self.assertEqual(summary["low_stock_count"], 1)
        self.assertEqual(summary["items"][0]["name"], "Arroz")
        self.assertTrue(summary["items"][0]["low_stock"])
        self.assertEqual(fetch.call_count, 2)

    def test_inventory_denies_missing_permission_before_database_read(self):
        supabase = MagicMock()
        with self.assertRaises(tools.AuthorizationError):
            self.run_tool("get_branch_inventory", {"branch_id": 17}, principal([]), supabase)
        supabase.table.assert_not_called()

    def test_product_search_is_limited_to_authorized_branch(self):
        rows = [{"id": 101, "name": "Arroz Premium", "sku": "AR-1"}]
        supabase = MagicMock()
        with patch.object(tools, "fetch_all_pages", return_value=rows):
            result = self.run_tool(
                "search_branch_products",
                {"branch_id": 17, "query": "arroz", "limit": 10},
                principal(["products.read"]),
                supabase,
            )
        self.assertEqual(result["result"]["products"], rows)
        self.assertTrue(result["result"]["read_only"])
        supabase.table.assert_called_with("products")

    def test_product_search_rejects_branch_outside_scope(self):
        supabase = MagicMock()
        with self.assertRaises(tools.AuthorizationError):
            self.run_tool(
                "search_branch_products",
                {"branch_id": 18, "query": "arroz"},
                principal(["products.read"]),
                supabase,
            )
        supabase.table.assert_not_called()

    def test_external_tool_execution_revalidates_tenant_consent(self):
        supabase = MagicMock()
        with patch.object(tools, "get_current_principal", return_value=principal(["inventory.read"])), \
             patch.object(tools, "require_active_organization_consents") as consent_check, \
             patch.object(tools, "fetch_all_pages", return_value=[]) :
            tools.execute_tool(
                supabase, "get_branch_inventory", {"branch_id": 17},
                approved_organization_ids=[11],
            )
        consent_check.assert_called_once_with(supabase, [11])

    def test_external_tool_cannot_escape_approved_organization_scope(self):
        current = principal(["inventory.read"])
        current["organizations"].append({"id": 12, "name": "Other Org", "is_active": True})
        current["branches"].append({"id": 18, "name": "Other Branch", "organization_id": 12, "is_active": True})
        current["permissions_by_branch"]["18"] = ["inventory.read"]
        supabase = MagicMock()
        with patch.object(tools, "get_current_principal", return_value=current), \
             patch.object(tools, "require_active_organization_consents"), \
             self.assertRaises(tools.AuthorizationError):
            tools.execute_tool(
                supabase, "get_branch_inventory", {"branch_id": 18},
                approved_organization_ids=[11],
            )
        supabase.table.assert_not_called()

    def test_price_history_requires_price_permission(self):
        supabase = MagicMock()
        with self.assertRaises(tools.AuthorizationError):
            self.run_tool(
                "get_product_price_history",
                {"branch_id": 17, "product_id": 101},
                principal(["products.read"]),
                supabase,
            )
        supabase.table.assert_not_called()

    def test_price_history_checks_product_branch_ownership(self):
        supabase = MagicMock()
        supabase.table.return_value.select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value.data = []
        with self.assertRaises(tools.AuthorizationError):
            self.run_tool(
                "get_product_price_history",
                {"branch_id": 17, "product_id": 999},
                principal(["prices.read"]),
                supabase,
            )
        self.assertEqual(supabase.table.call_args.args[0], "products")


if __name__ == "__main__":
    unittest.main()
