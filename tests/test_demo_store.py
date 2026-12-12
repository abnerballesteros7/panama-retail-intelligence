import tempfile
import unittest
from pathlib import Path

from src.demo_store import DemoStore, DemoStoreError


class DemoStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = DemoStore(Path(self.temp.name) / "demo.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def product(self, sku="TEST-1"):
        return next(row for row in self.store.list_products(include_inactive=True) if row["sku"] == sku)

    def test_seed_is_synthetic_and_persists_between_store_instances(self):
        self.assertEqual(self.store.dashboard_summary()["products"], 4)
        reopened = DemoStore(Path(self.temp.name) / "demo.sqlite3")
        self.assertEqual(reopened.dashboard_summary()["products"], 4)
        self.assertEqual(reopened.product if hasattr(reopened, "product") else len(reopened.list_products()), 4)

    def test_create_product_and_adjust_inventory(self):
        product_id = self.store.create_product(
            "TEST-1", "Producto de prueba", "Pruebas", "unidad",
            initial_stock=10, min_stock=3, price=2.5,
        )
        self.store.adjust_inventory(product_id, 5, "Recepción")
        self.store.adjust_inventory(product_id, -2, "Merma")
        product = self.product()
        self.assertEqual(product["stock"], 13)
        self.assertEqual(product["price"], 2.5)

    def test_inventory_cannot_become_negative(self):
        product_id = self.store.create_product("TEST-2", "Otro", initial_stock=2)
        with self.assertRaisesRegex(DemoStoreError, "supera"):
            self.store.adjust_inventory(product_id, -3, "Salida")

    def test_sale_is_atomic_and_decrements_inventory(self):
        product = self.product("DEMO-001")
        before = product["stock"]
        ticket = self.store.register_sale([
            {"product_id": product["id"], "quantity": 2}
        ])
        self.assertTrue(ticket.startswith("DEMO-"))
        self.assertEqual(self.product("DEMO-001")["stock"], before - 2)
        self.assertEqual(self.store.dashboard_summary()["tickets"], 1)

    def test_overselling_does_not_create_sale_or_movement(self):
        product_id = self.store.create_product("TEST-3", "Escaso", initial_stock=1, price=1)
        with self.assertRaisesRegex(DemoStoreError, "insuficiente"):
            self.store.register_sale([{"product_id": product_id, "quantity": 2}])
        self.assertEqual(self.store.dashboard_summary()["tickets"], 0)
        self.assertEqual(self.store.list_products(include_inactive=True)[-1]["stock"], 1)

    def test_csv_import_processes_valid_rows_and_reports_invalid_rows(self):
        csv_text = (
            "sku,name,category,unit,price,initial_stock,min_stock\n"
            "CSV-1,Producto CSV,Abarrotes,unidad,1.25,8,2\n"
            "CSV-2,,Abarrotes,unidad,1.25,8,2\n"
        )
        result = self.store.import_products_csv("productos.csv", csv_text)
        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["failed"], 1)
        self.assertEqual(self.product("CSV-1")["stock"], 8)

    def test_reset_restores_initial_scenario(self):
        self.store.create_product("EXTRA", "Extra")
        self.store.reset()
        self.assertEqual(self.store.dashboard_summary()["products"], 4)
        self.assertNotIn("EXTRA", [row["sku"] for row in self.store.list_products(include_inactive=True)])


if __name__ == "__main__":
    unittest.main()
