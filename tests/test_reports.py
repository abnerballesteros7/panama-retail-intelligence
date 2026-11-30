"""Offline tests for PRI SaaS business-report aggregation."""
import unittest

from src.reports import aggregate_report_rows


class BusinessReportAggregationTests(unittest.TestCase):
    def test_aggregates_daily_product_and_branch_totals(self):
        sales = [
            {"sale_date": "2026-11-29", "product_id": 1, "quantity_sold": "2", "total_amount": "5.50", "supermarket_id": 11},
            {"sale_date": "2026-11-29", "product_id": 1, "quantity_sold": "3", "total_amount": "7.25", "supermarket_id": 11},
            {"sale_date": "2026-11-30", "product_id": 2, "quantity_sold": "1", "total_amount": "4.00", "supermarket_id": 12},
        ]
        products = [{"id": 1, "name": "Arroz", "sku": "ARZ-1"}, {"id": 2, "name": "Leche", "sku": "LEC-1"}]
        branches = [{"id": 11, "name": "Sucursal A"}, {"id": 12, "name": "Sucursal B"}]
        daily, product_summary, branch_summary = aggregate_report_rows(sales, products, branches)
        self.assertEqual(daily["Ingresos"].tolist(), [12.75, 4.0])
        self.assertEqual(daily["Unidades"].tolist(), [5, 1])
        self.assertEqual(product_summary.iloc[0]["Producto"], "Arroz")
        self.assertEqual(product_summary.iloc[0]["Ingresos"], 12.75)
        self.assertEqual(len(branch_summary), 2)

    def test_unknown_product_and_branch_are_labeled_without_crashing(self):
        sales = [{"sale_date": "2026-11-30", "product_id": 999, "quantity_sold": 1, "total_amount": 2.5, "supermarket_id": 88}]
        daily, products, branches = aggregate_report_rows(sales, [], [])
        self.assertEqual(products.iloc[0]["Producto"], "Producto #999")
        self.assertEqual(branches.iloc[0]["Sucursal"], "Sucursal #88")
        self.assertEqual(daily.iloc[0]["Ingresos"], 2.5)

    def test_empty_sales_returns_stable_columns(self):
        daily, products, branches = aggregate_report_rows([], [], [])
        self.assertTrue(daily.empty)
        self.assertEqual(daily.columns.tolist(), ["Fecha", "Ingresos", "Unidades", "Registros"])
        self.assertEqual(products.columns.tolist(), ["Producto", "SKU", "Ingresos", "Unidades", "Registros"])
        self.assertEqual(branches.columns.tolist(), ["Sucursal", "Ingresos", "Unidades", "Registros"])

    def test_invalid_rows_are_excluded_from_aggregates(self):
        sales = [
            {"sale_date": "2026-11-30", "product_id": 1, "quantity_sold": 1, "total_amount": 2.5, "supermarket_id": 11},
            {"sale_date": "bad-date", "product_id": 1, "quantity_sold": 50, "total_amount": 500, "supermarket_id": 11},
        ]
        daily, products, branches = aggregate_report_rows(sales, [], [])
        self.assertEqual(len(daily), 1)
        self.assertEqual(daily.iloc[0]["Ingresos"], 2.5)
        self.assertEqual(products.iloc[0]["Unidades"], 1)


if __name__ == "__main__":
    unittest.main()
