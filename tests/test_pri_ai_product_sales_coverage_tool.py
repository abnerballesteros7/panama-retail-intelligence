"""Security and contract tests for PRI AI product sales coverage diagnostics."""
import unittest
from unittest.mock import patch

from src.pri_ai_core import tools


class ProductSalesCoverageToolTests(unittest.TestCase):
    def setUp(self):
        self.principal = {
            "user_id": "test-user",
            "platform_role": "owner",
            "is_super_admin": False,
            "branches": [
                {"id": 12, "organization_id": 7, "name": "Sucursal Test", "is_active": True}
            ],
            "permissions_by_branch": {"12": ["sales.read"]},
        }

    def test_tool_is_published_only_with_sales_read(self):
        definitions = tools.get_tool_definitions(self.principal)
        names = {item["function"]["name"] for item in definitions}
        self.assertIn("get_product_sales_coverage", names)

        denied = dict(self.principal)
        denied["permissions_by_branch"] = {"12": ["inventory.read"]}
        denied_names = {
            item["function"]["name"]
            for item in tools.get_tool_definitions(denied)
        }
        self.assertNotIn("get_product_sales_coverage", denied_names)

    def test_execution_reauthenticates_and_calls_read_only_evidence_loader(self):
        expected = {
            "status": "sales_coverage_observed",
            "sales_evidence_loaded": True,
            "forecast_eligible": False,
            "observations": [],
        }
        args = {
            "branch_id": 12,
            "product_id": 1500,
            "start_date": "2026-09-01",
            "end_date": "2026-11-30",
        }
        with (
            patch.object(tools, "get_current_principal", return_value=self.principal) as auth,
            patch.object(
                tools,
                "load_daily_sales_coverage_evidence",
                return_value=expected,
            ) as loader,
        ):
            result = tools.execute_tool(
                object(), "get_product_sales_coverage", args
            )

        auth.assert_called_once()
        loader.assert_called_once()
        self.assertEqual(loader.call_args.kwargs["branch_id"], 12)
        self.assertEqual(loader.call_args.kwargs["product_id"], 1500)
        self.assertEqual(loader.call_args.kwargs["start_date"], "2026-09-01")
        self.assertEqual(loader.call_args.kwargs["end_date"], "2026-11-30")
        self.assertEqual(result["result"], expected)
        self.assertTrue(result["ok"])

    def test_execution_rejects_branch_outside_verified_scope(self):
        args = {
            "branch_id": 99,
            "product_id": 1500,
            "start_date": "2026-09-01",
            "end_date": "2026-11-30",
        }
        with (
            patch.object(tools, "get_current_principal", return_value=self.principal),
            patch.object(tools, "load_daily_sales_coverage_evidence") as loader,
        ):
            with self.assertRaises(tools.AuthorizationError):
                tools.execute_tool(
                    object(), "get_product_sales_coverage", args
                )
        loader.assert_not_called()

    def test_invalid_period_and_unknown_arguments_are_rejected(self):
        base = {
            "branch_id": 12,
            "product_id": 1500,
            "start_date": "2026-11-30",
            "end_date": "2026-09-01",
        }
        with patch.object(tools, "get_current_principal", return_value=self.principal):
            with self.assertRaises(tools.ToolExecutionError):
                tools.execute_tool(
                    object(), "get_product_sales_coverage", base
                )
            with self.assertRaises(tools.ToolExecutionError):
                tools.execute_tool(
                    object(),
                    "get_product_sales_coverage",
                    {**base, "sql": "select * from daily_sales"},
                )


if __name__ == "__main__":
    unittest.main()
