import tempfile
import unittest
from pathlib import Path

from src.demo_auth import credentials_match
from src.demo_store import DemoStore, DemoStoreError


class DemoStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "demo.sqlite3"
        self.store = DemoStore(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def product(self, sku):
        return next(p for p in self.store.list_products(include_inactive=True) if p["sku"] == sku)

    def test_shared_login_compares_email_case_insensitively(self):
        self.assertTrue(credentials_match("DEMO@PRI.LOCAL", "secret", "demo@pri.local", "secret"))
        self.assertFalse(credentials_match("demo@pri.local", "wrong", "demo@pri.local", "secret"))
        self.assertFalse(credentials_match("demo@pri.local", "secret", "", "secret"))

    def test_synthetic_data_persists_when_store_reopens(self):
        self.assertEqual(self.store.dashboard_summary()["products"], 4)
        reopened = DemoStore(self.path)
        self.assertEqual(len(reopened.list_products()), 4)

    def test_create_product_and_adjust_inventory(self):
        product_id = self.store.create_product("TEST-1", "Producto", initial_stock=10, min_stock=3, price=2.5)
        self.store.adjust_inventory(product_id, 5, "Recepción")
        self.store.adjust_inventory(product_id, -2, "Merma")
        self.assertEqual(self.product("TEST-1")["stock"], 13)
        self.assertEqual(self.product("TEST-1")["price"], 2.5)

    def test_negative_inventory_is_rejected(self):
        product_id = self.store.create_product("TEST-2", "Producto", initial_stock=2)
        with self.assertRaises(DemoStoreError):
            self.store.adjust_inventory(product_id, -3, "Salida")

    def test_sale_creates_ticket_and_decrements_stock(self):
        product = self.product("DEMO-001")
        ticket = self.store.register_sale([{"product_id": product["id"], "quantity": 2}])
        self.assertTrue(ticket.startswith("DEMO-"))
        self.assertEqual(self.product("DEMO-001")["stock"], 40)
        self.assertEqual(self.store.dashboard_summary()["tickets"], 1)

    def test_overselling_is_rejected_without_creating_ticket(self):
        product_id = self.store.create_product("TEST-3", "Escaso", initial_stock=1, price=1)
        with self.assertRaises(DemoStoreError):
            self.store.register_sale([{"product_id": product_id, "quantity": 2}])
        self.assertEqual(self.store.dashboard_summary()["tickets"], 0)
        self.assertEqual(self.product("TEST-3")["stock"], 1)

    def test_csv_import_records_valid_and_invalid_rows(self):
        data = (
            "sku,name,category,unit,price,initial_stock,min_stock\n"
            "CSV-1,Producto CSV,Abarrotes,unidad,1.25,8,2\n"
            "CSV-2,,Abarrotes,unidad,1.25,8,2\n"
        )
        result = self.store.import_products_csv("productos.csv", data)
        self.assertEqual((result["processed"], result["failed"]), (1, 1))
        self.assertEqual(self.product("CSV-1")["stock"], 8)

    def test_foodtrace_lot_receipt_and_dispatch_update_general_stock(self):
        product = self.product("DEMO-001")
        lot_id = self.store.create_lot(
            product["id"], "LOT-2026-001", "Proveedor demo",
            "2026-12-01", "2027-01-15", 12,
        )
        self.assertEqual(self.product("DEMO-001")["stock"], 54)
        self.store.move_lot(lot_id, -3, "dispatch", "Tienda Centro", "Despacho")
        lot = next(item for item in self.store.list_lots() if item["id"] == lot_id)
        self.assertEqual(lot["balance"], 9)
        self.assertEqual(self.product("DEMO-001")["stock"], 51)

    def test_lot_rejects_expiry_before_receipt(self):
        product = self.product("DEMO-001")
        with self.assertRaises(DemoStoreError):
            self.store.create_lot(product["id"], "BAD-LOT", "", "2026-12-10", "2026-12-01", 1)

    def test_reset_restores_synthetic_baseline(self):
        self.store.create_product("EXTRA", "Extra")
        self.store.reset()
        self.assertEqual(self.store.dashboard_summary()["products"], 4)
        self.assertNotIn("EXTRA", [p["sku"] for p in self.store.list_products(include_inactive=True)])


if __name__ == "__main__":
    unittest.main()
