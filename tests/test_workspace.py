"""Offline tests for the role-aware PRI operational workspace."""
import unittest

from src.workspace import aggregate_sales, build_workspace_navigation


class WorkspaceNavigationTests(unittest.TestCase):
    def test_navigation_exposes_only_permissions_present_in_scope(self):
        pages = build_workspace_navigation(
            "employee",
            {"11": ["sales.read", "inventory.read"]},
        )
        self.assertEqual(
            pages,
            ["Inicio", "Ventas", "Inventario", "PRI AI"],
        )
        self.assertNotIn("Organización", pages)
        self.assertNotIn("Importaciones", pages)

    def test_owner_gets_organization_page_without_user_administration(self):
        pages = build_workspace_navigation(
            "owner",
            {"11": ["products.read", "reports.read"]},
        )
        self.assertIn("Organización", pages)
        self.assertIn("Productos", pages)
        self.assertIn("Reportes", pages)
        self.assertNotIn("Usuarios", pages)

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
        self.assertEqual(result["Fecha"].tolist(), ["2026-11-29", "2026-11-30"])
        self.assertEqual(result["Ingresos"].tolist(), [12.75, 4.0])
        self.assertEqual(result["Unidades"].tolist(), [5, 1])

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


if __name__ == "__main__":
    unittest.main()
