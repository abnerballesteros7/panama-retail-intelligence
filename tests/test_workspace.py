"""Offline tests for the role-aware PRI operational workspace."""
import unittest
import warnings

from src.workspace import aggregate_sales, build_workspace_navigation


class WorkspaceNavigationTests(unittest.TestCase):
    def test_employee_navigation_uses_only_branch_permissions(self):
        pages = build_workspace_navigation(
            "employee",
            {"11": ["sales.read", "inventory.read", "products.read"]},
        )
        self.assertEqual(
            pages,
            ["Inicio", "Ventas", "Inventario", "Productos", "PRI AI"],
        )
        self.assertNotIn("Organización", pages)
        self.assertNotIn("Importaciones", pages)
        self.assertNotIn("Precios", pages)
        self.assertNotIn("Reportes", pages)

    def test_analyst_navigation_includes_its_read_permissions(self):
        pages = build_workspace_navigation(
            "analyst",
            {"11": [
                "sales.read", "inventory.read", "products.read",
                "imports.read", "prices.read", "reports.read",
            ]},
        )
        self.assertEqual(
            pages,
            [
                "Inicio", "Ventas", "Inventario", "Productos",
                "Importaciones", "Precios", "Reportes", "PRI AI",
            ],
        )
        self.assertNotIn("Organización", pages)

    def test_manager_navigation_exposes_only_configured_read_pages(self):
        pages = build_workspace_navigation(
            "manager",
            {"11": [
                "sales.read", "inventory.read", "products.read",
                "imports.read", "prices.read", "reports.read",
                "products.update", "sales.update",
            ]},
        )
        self.assertIn("Ventas", pages)
        self.assertIn("Productos", pages)
        self.assertIn("Importaciones", pages)
        self.assertNotIn("Organización", pages)
        self.assertNotIn("Usuarios", pages)

    def test_owner_organization_page_requires_organization_permission(self):
        pages = build_workspace_navigation(
            "owner",
            {"11": ["products.read", "reports.read"]},
            {"6": ["organization.manage", "branches.manage"]},
        )
        self.assertIn("Organización", pages)
        self.assertIn("Productos", pages)
        self.assertIn("Reportes", pages)
        self.assertNotIn("Usuarios", pages)
        self.assertIn("Personal", pages)

    def test_owner_with_evidence_permissions_sees_evidence_page(self):
        pages = build_workspace_navigation(
            "owner",
            {"11": ["products.read", "operational_evidence.read"]},
            {"6": ["branches.manage"]},
        )
        self.assertIn("Evidencia operativa", pages)
        self.assertNotIn("Organización", pages)
        self.assertNotIn("Personal", pages)

    def test_manager_with_submit_permission_sees_evidence_page(self):
        pages = build_workspace_navigation(
            "manager",
            {"11": ["sales.read", "operational_evidence.read", "operational_evidence.submit"]},
        )
        self.assertIn("Evidencia operativa", pages)
        self.assertNotIn("Organización", pages)

    def test_analyst_with_read_permission_sees_evidence_page(self):
        pages = build_workspace_navigation(
            "analyst",
            {"11": ["reports.read", "operational_evidence.read"]},
        )
        self.assertIn("Evidencia operativa", pages)

    def test_branch_management_alone_does_not_grant_evidence_page(self):
        pages = build_workspace_navigation(
            "owner",
            {"11": ["products.read"]},
            {"6": ["branches.manage"]},
        )
        self.assertNotIn("Evidencia operativa", pages)
        self.assertNotIn("Organización", pages)
        self.assertNotIn("Personal", pages)

    def test_navigation_does_not_leak_permissions_between_selected_branches(self):
        branch_a_pages = build_workspace_navigation(
            "manager",
            {"11": ["sales.read"]},
        )
        branch_b_pages = build_workspace_navigation(
            "manager",
            {"12": ["inventory.read"]},
        )
        self.assertIn("Ventas", branch_a_pages)
        self.assertNotIn("Inventario", branch_a_pages)
        self.assertIn("Inventario", branch_b_pages)
        self.assertNotIn("Ventas", branch_b_pages)


class WorkspaceSalesAggregationTests(unittest.TestCase):
    def test_sales_aggregation_preserves_dates_and_totals(self):
        result = aggregate_sales([
            {
                "sale_date": "2026-11-29",
                "quantity_sold": "2",
                "total_amount": "5.50",
            },
            {
                "sale_date": "2026-11-29",
                "quantity_sold": "3",
                "total_amount": "7.25",
            },
            {
                "sale_date": "2026-11-30",
                "quantity_sold": "1",
                "total_amount": "4.00",
            },
        ])
        self.assertEqual(
            result["Fecha"].tolist(),
            ["2026-11-29", "2026-11-30"],
        )
        self.assertEqual(result["Ingresos"].tolist(), [12.75, 4.0])
        self.assertEqual(result["Unidades"].tolist(), [5, 1])

    def test_sales_aggregation_emits_no_future_warning(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error", FutureWarning)
            result = aggregate_sales([{
                "sale_date": "2026-11-29",
                "quantity_sold": 2,
                "total_amount": 5.50,
            }])
        self.assertEqual(result.loc[0, "Fecha"], "2026-11-29")

    def test_empty_sales_returns_stable_columns(self):
        result = aggregate_sales([])
        self.assertEqual(
            result.columns.tolist(),
            ["Fecha", "Ingresos", "Unidades"],
        )
        self.assertTrue(result.empty)

    def test_invalid_sales_shape_is_rejected(self):
        with self.assertRaises(ValueError):
            aggregate_sales([{"sale_date": "2026-11-29"}])

    def test_invalid_rows_are_discarded_without_corrupting_totals(self):
        result = aggregate_sales([
            {
                "sale_date": "2026-11-29",
                "quantity_sold": "2",
                "total_amount": "5.50",
            },
            {
                "sale_date": "not-a-date",
                "quantity_sold": "100",
                "total_amount": "1000",
            },
            {
                "sale_date": "2026-11-29",
                "quantity_sold": "bad",
                "total_amount": "10",
            },
        ])
        self.assertEqual(len(result), 1)
        self.assertEqual(result.loc[0, "Ingresos"], 5.50)
        self.assertEqual(result.loc[0, "Unidades"], 2)


if __name__ == "__main__":
    unittest.main()
