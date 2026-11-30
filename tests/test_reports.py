"""Offline tests for PRI SaaS business-report aggregation."""
import unittest

from src.reports import aggregate_report_rows, aggregate_ticket_report_rows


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

    def test_aggregates_individual_pos_tickets_and_product_lines(self):
        sales = [
            {"id": 1, "sold_at": "2026-11-29T10:00:00-05:00", "total_amount": "10.50", "supermarket_id": 11},
            {"id": 2, "sold_at": "2026-11-29T11:00:00-05:00", "total_amount": "4.00", "supermarket_id": 11},
            {"id": 3, "sold_at": "2026-11-30T00:30:00Z", "total_amount": "3.00", "supermarket_id": 12},
        ]
        items = [
            {"sale_id": 1, "product_id": 1, "quantity": "2", "unit_price": "5.00", "discount": "0.00", "supermarket_id": 11},
            {"sale_id": 1, "product_id": 2, "quantity": "1", "unit_price": "1.50", "discount": "1.00", "supermarket_id": 11},
            {"sale_id": 2, "product_id": 1, "quantity": "1", "unit_price": "4.00", "discount": "0.00", "supermarket_id": 11},
            {"sale_id": 3, "product_id": 2, "quantity": "2", "unit_price": "1.50", "discount": "0.00", "supermarket_id": 12},
        ]
        products = [
            {"id": 1, "name": "Arroz", "sku": "ARZ-1"},
            {"id": 2, "name": "Leche", "sku": "LEC-1"},
        ]
        branches = [{"id": 11, "name": "Sucursal A"}, {"id": 12, "name": "Sucursal B"}]
        daily, product_summary, branch_summary = aggregate_ticket_report_rows(
            sales, items, products, branches
        )
        self.assertEqual(daily["Fecha"].tolist(), ["2026-11-29", "2026-11-29"])
        self.assertEqual(daily["Ingresos"].tolist(), [14.5, 3.0])
        self.assertEqual(daily["Unidades"].tolist(), [3, 2])
        self.assertEqual(daily["Registros"].tolist(), [2, 1])
        self.assertEqual(product_summary.iloc[0]["Producto"], "Arroz")
        self.assertEqual(product_summary.iloc[0]["Unidades"], 3)
        self.assertEqual(len(branch_summary), 2)

    def test_ticket_headers_without_lines_keep_ticket_revenue(self):
        sales = [
            {"id": 9, "sold_at": "2026-11-30T10:00:00-05:00", "total_amount": 8, "supermarket_id": 11}
        ]
        daily, products, branches = aggregate_ticket_report_rows(
            sales, [], [], [{"id": 11, "name": "Sucursal A"}]
        )
        self.assertEqual(daily.iloc[0]["Ingresos"], 8)
        self.assertEqual(daily.iloc[0]["Unidades"], 0)
        self.assertTrue(products.empty)
        self.assertEqual(branches.iloc[0]["Registros"], 1)


if __name__ == "__main__":
    unittest.main()
