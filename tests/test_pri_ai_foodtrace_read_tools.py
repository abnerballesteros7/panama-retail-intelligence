"""Read-only FoodTrace tool tests for PRI AI."""
import unittest
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

from src.pri_ai_core import tools


def _principal(inventory_read=True):
    permissions = ["inventory.read"] if inventory_read else []
    return {
        "is_super_admin": False,
        "platform_role": "owner",
        "organizations": [{"id": 1, "name": "Lácteos Don Sergio", "is_active": True}],
        "branches": [{
            "id": 1, "name": "Sucursal Principal",
            "organization_id": 1, "is_active": True,
        }],
        "permissions_by_branch": {"1": permissions},
        "organization_roles": [{
            "organization_id": 1, "role_slug": "owner",
        }],
    }


class FoodTraceReadToolTests(unittest.TestCase):
    def _run(self, tool_name, args, pages, principal=None):
        supabase = MagicMock()
        with (
            patch.object(tools, "get_current_principal", return_value=principal or _principal()),
            patch.object(tools, "require_permission"),
            patch.object(tools, "fetch_all_pages", side_effect=pages),
        ):
            return tools.execute_tool(supabase, tool_name, args)

    def test_inventory_uses_movement_ledger_and_returns_real_lot_fields(self):
        result = self._run(
            "get_foodtrace_lot_inventory",
            {"branch_id": 1},
            [
                [{
                    "id": 7, "organization_id": 1, "branch_id": 1,
                    "item_id": 4, "lot_code": "DS-001", "supplier_id": 2,
                    "supplier_lot_code": "SUP-09", "lot_origin": "receipt",
                    "production_date": "2026-12-01", "expiry_date": "2026-12-20",
                    "quality_status": "released", "created_at": "2026-12-01T10:00:00Z",
                }],
                [{"lot_id": 7, "quantity_delta": "100"}, {"lot_id": 7, "quantity_delta": "-15.5"}],
                [{"id": 4, "item_code": "LECHE-1", "name": "Leche entera", "base_unit": "L"}],
                [{"id": 2, "name": "Proveedor A"}],
            ],
        )
        lot = result["result"]["lots"][0]
        self.assertEqual(lot["balance"], "84.5")
        self.assertEqual(lot["product"], "Leche entera")
        self.assertEqual(lot["supplier"], "Proveedor A")
        self.assertEqual(result["result"]["positive_balance_lots"], 1)

    def test_expiry_tool_only_returns_positive_balance_lots_in_window(self):
        expiry = (date.today() + timedelta(days=5)).isoformat()
        result = self._run(
            "get_foodtrace_expiring_lots",
            {"branch_id": 1, "days_ahead": 10},
            [
                [{
                    "id": 7, "organization_id": 1, "branch_id": 1,
                    "item_id": 4, "lot_code": "DS-001", "supplier_id": None,
                    "supplier_lot_code": None, "lot_origin": "receipt",
                    "production_date": "2026-12-01", "expiry_date": expiry,
                    "quality_status": "released", "created_at": "2026-12-01T10:00:00Z",
                }, {
                    "id": 8, "organization_id": 1, "branch_id": 1,
                    "item_id": 4, "lot_code": "DS-EMPTY", "supplier_id": None,
                    "supplier_lot_code": None, "lot_origin": "receipt",
                    "production_date": "2026-12-01", "expiry_date": expiry,
                    "quality_status": "released", "created_at": "2026-12-01T10:00:00Z",
                }],
                [{"lot_id": 7, "quantity_delta": "20"}, {"lot_id": 8, "quantity_delta": "-20"}],
                [{"id": 4, "item_code": "LECHE-1", "name": "Leche entera", "base_unit": "L"}],
                [],
            ],
        )
        self.assertEqual(result["result"]["count"], 1)
        self.assertEqual(result["result"]["lots"][0]["lot_code"], "DS-001")
        self.assertEqual(result["result"]["lots"][0]["days_until_expiry"], 5)

    def test_inventory_tool_is_not_exposed_without_inventory_read(self):
        definitions = tools.get_tool_definitions(_principal(inventory_read=False))
        names = {item["function"]["name"] for item in definitions}
        self.assertNotIn("get_foodtrace_lot_inventory", names)
        self.assertNotIn("get_foodtrace_expiring_lots", names)

    def test_expiry_window_is_bounded(self):
        with self.assertRaises(tools.ToolExecutionError):
            tools._get_foodtrace_expiring_lots(
                MagicMock(), _principal(), {"branch_id": 1, "days_ahead": 999}
            )


if __name__ == "__main__":
    unittest.main()
