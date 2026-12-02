"""Regression tests for page-level tenant and branch authorization gates.

These tests exercise the UI entry points with a principal that can see a branch
but has no permissions there. A denied page must stop before querying or
mutating tenant data; database RLS remains the independent enforcement layer.
"""
import unittest
from unittest.mock import Mock, patch

from src import imports, inventory, prices, products, reports


class OperationalPageAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.branch = {"id": 11, "name": "Sucursal de prueba", "is_active": True}
        self.principal = {
            "is_super_admin": False,
            "branches": [self.branch],
            "organizations": [],
            "permissions_by_branch": {"11": []},
            "permissions_by_organization": {},
        }
        self.supabase = Mock()

    def _assert_denied_without_database_access(self, module, render):
        with patch.object(module.st, "subheader"), patch.object(
            module.st, "info"
        ):
            render()
        self.supabase.table.assert_not_called()
        self.supabase.rpc.assert_not_called()

    def test_products_page_stops_without_read_or_create_permission(self):
        self._assert_denied_without_database_access(
            products,
            lambda: products.render_products_page(
                self.supabase, self.principal, [self.branch]
            ),
        )

    def test_inventory_page_stops_without_inventory_read_permission(self):
        self._assert_denied_without_database_access(
            inventory,
            lambda: inventory.render_inventory_page(
                self.supabase, self.principal, [self.branch]
            ),
        )

    def test_prices_page_stops_without_price_read_permission(self):
        self._assert_denied_without_database_access(
            prices,
            lambda: prices.render_prices_page(
                self.supabase, self.principal, [self.branch]
            ),
        )

    def test_imports_page_stops_without_import_read_permission(self):
        self._assert_denied_without_database_access(
            imports,
            lambda: imports.render_imports_page(
                self.supabase, self.principal, [self.branch]
            ),
        )

    def test_sales_page_stops_without_sales_and_report_permissions(self):
        self._assert_denied_without_database_access(
            reports,
            lambda: reports.render_sales_page(
                self.supabase, self.principal, [self.branch]
            ),
        )

    def test_reports_page_stops_without_sales_and_report_permissions(self):
        self._assert_denied_without_database_access(
            reports,
            lambda: reports.render_reports_page(
                self.supabase, self.principal, [self.branch]
            ),
        )


if __name__ == "__main__":
    unittest.main()
