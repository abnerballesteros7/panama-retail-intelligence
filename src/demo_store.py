"""Isolated SQLite data engine for the PRI Demo Center.

This module is deliberately independent from Supabase and production clients.
Set PRI_DEMO_DB_PATH to a persistent mounted path when the host provides one.
"""
from __future__ import annotations

import csv
import io
import os
import sqlite3
from pathlib import Path
from typing import Any


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS demo_products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    unit TEXT NOT NULL DEFAULT 'unidad',
    min_stock REAL NOT NULL DEFAULT 0 CHECK (min_stock >= 0),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS demo_inventory_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES demo_products(id),
    movement_type TEXT NOT NULL CHECK (movement_type IN ('opening', 'in', 'out', 'adjustment', 'sale')),
    quantity_delta REAL NOT NULL CHECK (quantity_delta != 0),
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS demo_sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_number TEXT NOT NULL UNIQUE,
    total REAL NOT NULL CHECK (total >= 0),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS demo_sale_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sale_id INTEGER NOT NULL REFERENCES demo_sales(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES demo_products(id),
    quantity REAL NOT NULL CHECK (quantity > 0),
    unit_price REAL NOT NULL CHECK (unit_price >= 0),
    line_total REAL NOT NULL CHECK (line_total >= 0)
);
CREATE TABLE IF NOT EXISTS demo_price_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES demo_products(id),
    price REAL NOT NULL CHECK (price >= 0),
    source TEXT NOT NULL DEFAULT 'manual',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS demo_imports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    processed_rows INTEGER NOT NULL DEFAULT 0,
    failed_rows INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS demo_import_errors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    import_id INTEGER NOT NULL REFERENCES demo_imports(id) ON DELETE CASCADE,
    row_number INTEGER NOT NULL,
    message TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS demo_lots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES demo_products(id),
    lot_code TEXT NOT NULL UNIQUE,
    supplier TEXT NOT NULL DEFAULT '',
    received_on TEXT NOT NULL,
    expires_on TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS demo_lot_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lot_id INTEGER NOT NULL REFERENCES demo_lots(id),
    quantity_delta REAL NOT NULL CHECK (quantity_delta != 0),
    movement_type TEXT NOT NULL CHECK (movement_type IN ('received', 'transfer_in', 'transfer_out', 'dispatch', 'adjustment')),
    destination TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_demo_movements_product ON demo_inventory_movements(product_id);
CREATE INDEX IF NOT EXISTS idx_demo_sales_created ON demo_sales(created_at);
CREATE INDEX IF NOT EXISTS idx_demo_prices_product ON demo_price_history(product_id, created_at);
"""


class DemoStoreError(ValueError):
    """Raised when a demo operation violates its business rules."""


class DemoStore:
    """Small transactional store for synthetic demo data only."""

    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 15000")
        return connection

    def initialize(self) -> None:
        with self.connect() as db:
            db.executescript(SCHEMA)
            count = db.execute("SELECT COUNT(*) FROM demo_products").fetchone()[0]
            if count == 0:
                self._seed(db)

    @staticmethod
    def _seed(db: sqlite3.Connection) -> None:
        samples = [
            ("DEMO-001", "Arroz especial 5 lb", "Abarrotes", "bolsa", 20, 42, 4.85),
            ("DEMO-002", "Aceite vegetal 1 L", "Abarrotes", "unidad", 12, 8, 2.75),
            ("DEMO-003", "Leche entera 1 L", "Lácteos", "unidad", 18, 6, 1.45),
            ("DEMO-004", "Café molido 250 g", "Bebidas", "paquete", 10, 31, 3.25),
        ]
        for sku, name, category, unit, minimum, stock, price in samples:
            cursor = db.execute(
                """INSERT INTO demo_products(sku,name,category,unit,min_stock)
                   VALUES(?,?,?,?,?)""",
                (sku, name, category, unit, minimum),
            )
            product_id = cursor.lastrowid
            db.execute(
                """INSERT INTO demo_inventory_movements
                   (product_id,movement_type,quantity_delta,reason)
                   VALUES(?,?,?,?)""",
                (product_id, "opening", stock, "Inventario inicial de demostración"),
            )
            db.execute(
                "INSERT INTO demo_price_history(product_id,price,source) VALUES(?,?,?)",
                (product_id, price, "seed"),
            )

    def reset(self) -> None:
        """Restore the synthetic starting scenario; no production data is touched."""
        with self.connect() as db:
            for table in (
                "demo_lot_movements", "demo_lots", "demo_import_errors", "demo_imports", "demo_sale_lines",
                "demo_sales", "demo_price_history", "demo_inventory_movements",
                "demo_products",
            ):
                db.execute(f"DELETE FROM {table}")
            self._seed(db)
            db.execute("DELETE FROM sqlite_sequence WHERE name LIKE 'demo_%'")

    @staticmethod
    def _number(value: Any, label: str, *, allow_zero: bool = True) -> float:
        try:
            result = float(value)
        except (TypeError, ValueError):
            raise DemoStoreError(f"{label}: valor numérico no válido.") from None
        if result != result or result in (float("inf"), float("-inf")):
            raise DemoStoreError(f"{label}: valor numérico no válido.")
        if result < 0 or (not allow_zero and result == 0):
            raise DemoStoreError(f"{label}: el valor debe ser {'positivo' if not allow_zero else 'no negativo'}.")
        return result

    @staticmethod
    def _balance(db: sqlite3.Connection, product_id: int) -> float:
        row = db.execute(
            "SELECT COALESCE(SUM(quantity_delta),0) FROM demo_inventory_movements WHERE product_id=?",
            (product_id,),
        ).fetchone()
        return float(row[0])

    def list_products(self, search: str = "", *, include_inactive: bool = False) -> list[dict[str, Any]]:
        query = """
            SELECT p.*, COALESCE(SUM(m.quantity_delta),0) AS stock,
                   (SELECT ph.price FROM demo_price_history ph
                    WHERE ph.product_id=p.id ORDER BY ph.id DESC LIMIT 1) AS price
            FROM demo_products p
            LEFT JOIN demo_inventory_movements m ON m.product_id=p.id
            WHERE (? OR p.is_active=1)
              AND (p.sku LIKE ? OR p.name LIKE ? OR p.category LIKE ?)
            GROUP BY p.id ORDER BY p.name COLLATE NOCASE
        """
        term = f"%{str(search).strip()}%"
        with self.connect() as db:
            return [dict(row) for row in db.execute(query, (include_inactive, term, term, term))]

    def create_product(
        self, sku: str, name: str, category: str = "", unit: str = "unidad",
        *, initial_stock: float = 0, min_stock: float = 0, price: float = 0,
    ) -> int:
        sku, name = str(sku).strip(), str(name).strip()
        if not sku or not name:
            raise DemoStoreError("SKU y nombre son obligatorios.")
        stock = self._number(initial_stock, "Existencia")
        minimum = self._number(min_stock, "Stock mínimo")
        amount = self._number(price, "Precio")
        with self.connect() as db:
            try:
                cursor = db.execute(
                    "INSERT INTO demo_products(sku,name,category,unit,min_stock) VALUES(?,?,?,?,?)",
                    (sku, name, str(category).strip(), str(unit).strip() or "unidad", minimum),
                )
            except sqlite3.IntegrityError as exc:
                raise DemoStoreError("Ya existe un producto con ese SKU.") from exc
            product_id = int(cursor.lastrowid)
            if stock:
                db.execute(
                    """INSERT INTO demo_inventory_movements
                       (product_id,movement_type,quantity_delta,reason) VALUES(?,?,?,?)""",
                    (product_id, "opening", stock, "Existencia inicial"),
                )
            db.execute(
                "INSERT INTO demo_price_history(product_id,price,source) VALUES(?,?,?)",
                (product_id, amount, "manual"),
            )
            return product_id

    def update_product(self, product_id: int, **fields: Any) -> None:
        allowed = {"sku", "name", "category", "unit", "min_stock", "is_active"}
        changes = {key: value for key, value in fields.items() if key in allowed}
        if not changes:
            raise DemoStoreError("No hay campos válidos para actualizar.")
        if "sku" in changes and not str(changes["sku"]).strip():
            raise DemoStoreError("El SKU es obligatorio.")
        if "name" in changes and not str(changes["name"]).strip():
            raise DemoStoreError("El nombre es obligatorio.")
        if "min_stock" in changes:
            changes["min_stock"] = self._number(changes["min_stock"], "Stock mínimo")
        if "is_active" in changes:
            changes["is_active"] = int(bool(changes["is_active"]))
        columns = ", ".join(f"{key}=?" for key in changes)
        with self.connect() as db:
            cursor = db.execute(
                f"UPDATE demo_products SET {columns} WHERE id=?",
                (*changes.values(), int(product_id)),
            )
            if cursor.rowcount != 1:
                raise DemoStoreError("Producto no encontrado.")

    def adjust_inventory(self, product_id: int, quantity_delta: float, reason: str) -> None:
        delta = self._number(abs(float(quantity_delta)), "Cantidad", allow_zero=False)
        delta = delta if float(quantity_delta) > 0 else -delta
        if not str(reason).strip():
            raise DemoStoreError("Indica el motivo del movimiento.")
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM demo_products WHERE id=? AND is_active=1", (product_id,)).fetchone():
                raise DemoStoreError("Producto no encontrado o inactivo.")
            if self._balance(db, product_id) + delta < 0:
                raise DemoStoreError("La salida supera la existencia disponible.")
            db.execute(
                """INSERT INTO demo_inventory_movements
                   (product_id,movement_type,quantity_delta,reason) VALUES(?,?,?,?)""",
                (product_id, "in" if delta > 0 else "out", delta, str(reason).strip()),
            )

    def set_price(self, product_id: int, price: float, source: str = "manual") -> None:
        amount = self._number(price, "Precio")
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM demo_products WHERE id=?", (product_id,)).fetchone():
                raise DemoStoreError("Producto no encontrado.")
            db.execute(
                "INSERT INTO demo_price_history(product_id,price,source) VALUES(?,?,?)",
                (product_id, amount, str(source).strip() or "manual"),
            )

    def register_sale(self, lines: list[dict[str, Any]]) -> str:
        if not lines:
            raise DemoStoreError("Agrega al menos un producto a la venta.")
        normalized: list[tuple[int, float, float]] = []
        with self.connect() as db:
            total = 0.0
            for line in lines:
                product_id = int(line["product_id"])
                quantity = self._number(line.get("quantity"), "Cantidad", allow_zero=False)
                product = db.execute(
                    """SELECT p.id, p.is_active,
                       (SELECT price FROM demo_price_history WHERE product_id=p.id ORDER BY id DESC LIMIT 1) price
                       FROM demo_products p WHERE p.id=?""",
                    (product_id,),
                ).fetchone()
                if not product or not product["is_active"]:
                    raise DemoStoreError("Uno de los productos no está disponible.")
                price = self._number(line.get("unit_price", product["price"] or 0), "Precio")
                if self._balance(db, product_id) < quantity:
                    raise DemoStoreError("Existencia insuficiente para completar la venta.")
                normalized.append((product_id, quantity, price))
                total += quantity * price
            cursor = db.execute(
                "INSERT INTO demo_sales(ticket_number,total) VALUES(?,?)",
                (f"DEMO-{os.urandom(5).hex().upper()}", round(total, 2)),
            )
            sale_id = int(cursor.lastrowid)
            for product_id, quantity, price in normalized:
                db.execute(
                    """INSERT INTO demo_sale_lines(sale_id,product_id,quantity,unit_price,line_total)
                       VALUES(?,?,?,?,?)""",
                    (sale_id, product_id, quantity, price, round(quantity * price, 2)),
                )
                db.execute(
                    """INSERT INTO demo_inventory_movements
                       (product_id,movement_type,quantity_delta,reason)
                       VALUES(?,?,?,?)""",
                    (product_id, "sale", -quantity, f"Venta {sale_id}"),
                )
            return str(db.execute(
                "SELECT ticket_number FROM demo_sales WHERE id=?", (sale_id,)
            ).fetchone()[0])

    def import_products_csv(self, filename: str, content: str) -> dict[str, Any]:
        required = {"sku", "name", "category", "unit", "price", "initial_stock", "min_stock"}
        try:
            reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
            if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
                raise DemoStoreError("El CSV debe incluir: " + ", ".join(sorted(required)))
            rows = list(reader)
        except csv.Error as exc:
            raise DemoStoreError("No se pudo leer el CSV.") from exc
        processed, errors = 0, []
        with self.connect() as db:
            cursor = db.execute(
                "INSERT INTO demo_imports(filename) VALUES(?)", (str(filename)[:240] or "productos.csv",)
            )
            import_id = int(cursor.lastrowid)
            for row_number, row in enumerate(rows, start=2):
                try:
                    sku, name = str(row.get("sku") or "").strip(), str(row.get("name") or "").strip()
                    if not sku or not name:
                        raise DemoStoreError("SKU y nombre son obligatorios.")
                    price = self._number(row.get("price"), "Precio")
                    stock = self._number(row.get("initial_stock"), "Existencia")
                    minimum = self._number(row.get("min_stock"), "Stock mínimo")
                    product = db.execute("SELECT id FROM demo_products WHERE sku=?", (sku,)).fetchone()
                    if product:
                        raise DemoStoreError("El SKU ya existe.")
                    product_id = db.execute(
                        """INSERT INTO demo_products(sku,name,category,unit,min_stock)
                           VALUES(?,?,?,?,?)""",
                        (sku, name, str(row.get("category") or "").strip(),
                         str(row.get("unit") or "unidad").strip() or "unidad", minimum),
                    ).lastrowid
                    if stock:
                        db.execute(
                            """INSERT INTO demo_inventory_movements
                               (product_id,movement_type,quantity_delta,reason) VALUES(?,?,?,?)""",
                            (product_id, "opening", stock, "Importación CSV"),
                        )
                    db.execute(
                        "INSERT INTO demo_price_history(product_id,price,source) VALUES(?,?,?)",
                        (product_id, price, "csv"),
                    )
                    processed += 1
                except (DemoStoreError, sqlite3.IntegrityError) as exc:
                    errors.append((row_number, str(exc) or "Fila no válida."))
            for row_number, message in errors:
                db.execute(
                    "INSERT INTO demo_import_errors(import_id,row_number,message) VALUES(?,?,?)",
                    (import_id, row_number, message),
                )
            db.execute(
                "UPDATE demo_imports SET processed_rows=?,failed_rows=? WHERE id=?",
                (processed, len(errors), import_id),
            )
        return {"import_id": import_id, "processed": processed, "failed": len(errors),
                "errors": [{"row": row, "message": message} for row, message in errors]}


    def create_lot(
        self, product_id: int, lot_code: str, supplier: str,
        received_on: str, expires_on: str, quantity: float,
    ) -> int:
        from datetime import date
        code = str(lot_code).strip()
        if not code:
            raise DemoStoreError("El código de lote es obligatorio.")
        try:
            received = date.fromisoformat(str(received_on))
            expires = date.fromisoformat(str(expires_on))
        except ValueError:
            raise DemoStoreError("Las fechas del lote no son válidas.") from None
        if expires < received:
            raise DemoStoreError("El vencimiento no puede ser anterior a la recepción.")
        amount = self._number(quantity, "Cantidad recibida", allow_zero=False)
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM demo_products WHERE id=? AND is_active=1", (product_id,)).fetchone():
                raise DemoStoreError("Producto no encontrado o inactivo.")
            try:
                cursor = db.execute(
                    """INSERT INTO demo_lots(product_id,lot_code,supplier,received_on,expires_on)
                       VALUES(?,?,?,?,?)""",
                    (product_id, code, str(supplier).strip(), received.isoformat(), expires.isoformat()),
                )
            except sqlite3.IntegrityError as exc:
                raise DemoStoreError("Ya existe un lote con ese código.") from exc
            lot_id = int(cursor.lastrowid)
            db.execute(
                """INSERT INTO demo_lot_movements
                   (lot_id,quantity_delta,movement_type,reason)
                   VALUES(?,?,?,?)""",
                (lot_id, amount, "received", "Recepción inicial del lote"),
            )
            db.execute(
                """INSERT INTO demo_inventory_movements
                   (product_id,movement_type,quantity_delta,reason)
                   VALUES(?,?,?,?)""",
                (product_id, "in", amount, f"Recepción lote {code}"),
            )
            return lot_id

    def move_lot(self, lot_id: int, quantity_delta: float, movement_type: str,
                 destination: str = "", reason: str = "") -> None:
        allowed = {"transfer_in", "transfer_out", "dispatch", "adjustment"}
        if movement_type not in allowed:
            raise DemoStoreError("Tipo de movimiento de lote no válido.")
        amount = self._number(abs(float(quantity_delta)), "Cantidad", allow_zero=False)
        delta = amount if float(quantity_delta) > 0 else -amount
        if movement_type in {"transfer_out", "dispatch"}:
            delta = -abs(delta)
        elif movement_type in {"transfer_in"}:
            delta = abs(delta)
        if not str(reason).strip():
            raise DemoStoreError("Indica el motivo del movimiento.")
        with self.connect() as db:
            lot = db.execute("SELECT product_id FROM demo_lots WHERE id=?", (lot_id,)).fetchone()
            if not lot:
                raise DemoStoreError("Lote no encontrado.")
            balance = float(db.execute(
                "SELECT COALESCE(SUM(quantity_delta),0) FROM demo_lot_movements WHERE lot_id=?",
                (lot_id,),
            ).fetchone()[0])
            if balance + delta < 0:
                raise DemoStoreError("El movimiento supera la existencia disponible del lote.")
            db.execute(
                """INSERT INTO demo_lot_movements
                   (lot_id,quantity_delta,movement_type,destination,reason)
                   VALUES(?,?,?,?,?)""",
                (lot_id, delta, movement_type, str(destination).strip(), str(reason).strip()),
            )
            db.execute(
                """INSERT INTO demo_inventory_movements
                   (product_id,movement_type,quantity_delta,reason)
                   VALUES(?,?,?,?)""",
                (lot["product_id"], "in" if delta > 0 else "out", delta,
                 f"Lote {lot_id}: {reason.strip()}"),
            )

    def list_lots(self) -> list[dict[str, Any]]:
        from datetime import date
        with self.connect() as db:
            rows = db.execute(
                """SELECT l.*,p.sku,p.name,
                   COALESCE(SUM(m.quantity_delta),0) AS balance
                   FROM demo_lots l JOIN demo_products p ON p.id=l.product_id
                   LEFT JOIN demo_lot_movements m ON m.lot_id=l.id
                   GROUP BY l.id ORDER BY l.expires_on,l.lot_code"""
            ).fetchall()
        today = date.today()
        result = []
        for row in rows:
            item = dict(row)
            expiry = date.fromisoformat(item["expires_on"])
            item["status"] = "Vencido" if expiry < today else (
                "Por vencer" if (expiry - today).days <= 30 else "Vigente"
            )
            result.append(item)
        return result

    def dashboard_summary(self) -> dict[str, Any]:
        with self.connect() as db:
            products = db.execute(
                """SELECT COUNT(*) total,
                   SUM(CASE WHEN stock <= min_stock THEN 1 ELSE 0 END) low_stock
                   FROM (SELECT p.id,p.min_stock,COALESCE(SUM(m.quantity_delta),0) stock
                         FROM demo_products p LEFT JOIN demo_inventory_movements m
                         ON m.product_id=p.id WHERE p.is_active=1 GROUP BY p.id)"""
            ).fetchone()
            sales = db.execute(
                "SELECT COUNT(*) tickets, COALESCE(SUM(total),0) revenue FROM demo_sales"
            ).fetchone()
            return {"products": int(products["total"] or 0),
                    "low_stock": int(products["low_stock"] or 0),
                    "tickets": int(sales["tickets"] or 0),
                    "revenue": float(sales["revenue"] or 0)}

    def list_sales(self) -> list[dict[str, Any]]:
        with self.connect() as db:
            return [dict(row) for row in db.execute(
                """SELECT s.id,s.ticket_number,s.total,s.created_at,
                   COUNT(l.id) line_count FROM demo_sales s
                   LEFT JOIN demo_sale_lines l ON l.sale_id=s.id
                   GROUP BY s.id ORDER BY s.id DESC"""
            )]

    def list_movements(self, limit: int = 500) -> list[dict[str, Any]]:
        with self.connect() as db:
            return [dict(row) for row in db.execute(
                """SELECT m.*,p.sku,p.name FROM demo_inventory_movements m
                   JOIN demo_products p ON p.id=m.product_id
                   ORDER BY m.id DESC LIMIT ?""", (max(1, min(int(limit), 2000)),)
            )]


def default_demo_db_path() -> Path:
    configured = os.environ.get("PRI_DEMO_DB_PATH")
    if configured:
        return Path(configured).expanduser()
    return Path(__file__).resolve().parents[1] / "data" / "demo_center.sqlite3"


def get_demo_store():
    """Return only a configured tenant-scoped remote store for the public app.

    SQLite remains available for local development/tests only when an explicit
    PRI_DEMO_DB_PATH is supplied. Streamlit Community Cloud must not silently
    fall back to ephemeral local storage.
    """
    import streamlit as st

    try:
        database_url = str(st.secrets.get("PRI_DEMO_DATABASE_URL", "")).strip()
    except Exception:
        database_url = ""
    tenant_slug = str(st.session_state.get("pri_demo_tenant_slug", "")).strip()

    if database_url:
        if not tenant_slug:
            raise DemoStoreError("La sesión no está vinculada a una organización de demostración.")
        from src.demo_store_postgres import PostgresDemoStore
        store = PostgresDemoStore(database_url, tenant_slug)
        store.initialize()
        return store

    configured_path = os.environ.get("PRI_DEMO_DB_PATH")
    if configured_path:
        return DemoStore(Path(configured_path).expanduser())

    raise DemoStoreError(
        "El almacenamiento persistente de PRI Demo Center no está configurado. "
        "No se utilizará SQLite temporal en el entorno público."
    )
