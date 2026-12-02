"""Regression tests for read-only roles across operational pages.

A principal with read permission but no write permissions must retain the
read-only view without exposing or invoking create/update/delete workflows.
Database RLS remains the independent enforcement boundary.
"""
import unittest
from unittest.mock import Mock, patch

from src import imports, inventory, prices, products


class ReadOnlyRoleWriteSeparationTests(unittest.TestCase):
    def setUp(self):
        self.branch = {"id": 11, "name": "Sucursal de prueba", "is_active": True}
        self.principal = {"is_super_admin": False, "user_id": "analyst-1"}
        self.supabase = Mock()

    def _permission(self, allowed):
        return lambda principal, permission, branch_id=None, organization_id=None: (
            permission in allowed and branch_id in (None, 11)
        )

    def test_products_read_only_role_cannot_create_update_or_delete(self):
        product = {
            "id": 101, "supermarket_id": 11, "name": "Arroz",
            "sku": "A-1", "barcode": None, "brand": None,
            "category": None, "unit": "unidad", "is_active": True,
        }
        with patch.object(products, "has_permission", side_effect=self._permission({"products.read"})), \
             patch.object(products, "fetch_all_pages", return_value=[product]), \
             patch.object(products.st, "subheader"), \
             patch.object(products.st, "caption"), \
             patch.object(products.st, "toggle", return_value=True), \
             patch.object(products.st, "dataframe"):
            products.render_products_page(self.supabase, self.principal, [self.branch])

        self.supabase.table.return_value.insert.assert_not_called()
        self.supabase.table.return_value.update.assert_not_called()
        self.supabase.table.return_value.delete.assert_not_called()

    def test_inventory_read_only_role_cannot_open_movement_or_minimum_stock_forms(self):
        inventory_rows = [{
            "id": 1, "supermarket_id": 11, "product_id": 101,
            "stock_quantity": 8, "minimum_stock": 2, "updated_at": "2026-12-01",
        }]
        product_rows = [{"id": 101, "name": "Arroz", "sku": "A-1", "unit": "unidad", "is_active": True}]
        with patch.object(inventory, "has_permission", side_effect=self._permission({"inventory.read"})), \
             patch.object(inventory, "_load_branch_inventory", return_value=(inventory_rows, product_rows, [])), \
             patch.object(inventory, "_render_movement_form") as movement_form, \
             patch.object(inventory, "_render_minimum_stock_form") as minimum_form, \
             patch.object(inventory.st, "subheader"), \
             patch.object(inventory.st, "caption"), \
             patch.object(inventory.st, "info"), \
             patch.object(inventory.st, "dataframe"), \
             patch.object(inventory.st, "columns", return_value=[Mock(), Mock(), Mock()]):
            inventory.render_inventory_page(self.supabase, self.principal, [self.branch])

        movement_form.assert_not_called()
        minimum_form.assert_not_called()
        self.supabase.table.return_value.insert.assert_not_called()
        self.supabase.table.return_value.upsert.assert_not_called()

    def test_prices_read_only_role_cannot_open_create_or_update_forms(self):
        history = [{
            "id": 1, "supermarket_id": 11, "product_id": 101,
            "price": 2.5, "recorded_at": "2026-12-01", "source": "pos",
        }]
        product_rows = [{"id": 101, "name": "Arroz", "sku": "A-1", "is_active": True}]
        with patch.object(prices, "has_permission", side_effect=self._permission({"prices.read"})), \
             patch.object(prices, "_load_branch_data", return_value=(history, product_rows)), \
             patch.object(prices, "_render_create_form") as create_form, \
             patch.object(prices, "_render_update_form") as update_form, \
             patch.object(prices.st, "subheader"), \
             patch.object(prices.st, "caption"), \
             patch.object(prices.st, "metric"), \
             patch.object(prices.st, "dataframe"):
            prices.render_prices_page(self.supabase, self.principal, [self.branch])

        create_form.assert_not_called()
        update_form.assert_not_called()
        self.supabase.table.return_value.insert.assert_not_called()
        self.supabase.table.return_value.update.assert_not_called()

    def test_imports_read_only_role_sees_history_without_upload_workflow(self):
        with patch.object(imports, "has_permission", side_effect=self._permission({"imports.read"})), \
             patch.object(imports, "_history", return_value=[]), \
             patch.object(imports.st, "subheader"), \
             patch.object(imports.st, "caption"), \
             patch.object(imports.st, "divider"), \
             patch.object(imports.st, "info"):
            imports.render_imports_page(self.supabase, self.principal, [self.branch])

        self.supabase.table.return_value.insert.assert_not_called()
        self.supabase.table.return_value.update.assert_not_called()
        self.supabase.table.return_value.upsert.assert_not_called()
        self.supabase.rpc.assert_not_called()


if __name__ == "__main__":
    unittest.main()
