"""Tenant-scoped PostgreSQL store for the synthetic PRI Demo Center.

The schema is provisioned separately in the dedicated Neon project. This adapter
never creates or modifies production/Supabase objects.
"""
from __future__ import annotations

import csv
import io
import os
from datetime import date
from typing import Any

import psycopg
from psycopg.rows import dict_row


class DemoStoreError(ValueError):
    """Raised when a demo operation violates its business rules."""


class PostgresDemoStore:
    def __init__(self, database_url: str, tenant_slug: str):
        if not database_url or not tenant_slug:
            raise DemoStoreError("Falta la conexión o el tenant de demostración.")
        self.database_url = database_url
        self.tenant_slug = tenant_slug.strip()
        with self.connect() as db:
            tenant = db.execute(
                "SELECT id FROM demo_tenants WHERE slug=%s AND is_active=true",
                (self.tenant_slug,),
            ).fetchone()
        if not tenant:
            raise DemoStoreError("La organización de demostración no existe o está inactiva.")
        self.tenant_id = tenant["id"]

    def connect(self):
        return psycopg.connect(
            self.database_url,
            row_factory=dict_row,
            connect_timeout=10,
            options="-c statement_timeout=15000",
        )

    @staticmethod
    def _number(value: Any, label: str, *, allow_zero: bool = True) -> float:
        try:
            result = float(value)
        except (TypeError, ValueError):
            raise DemoStoreError(f"{label}: valor numérico no válido.") from None
        if result != result or result in (float("inf"), float("-inf")):
            raise DemoStoreError(f"{label}: valor numérico no válido.")
        if result < 0 or (not allow_zero and result == 0):
            raise DemoStoreError(
                f"{label}: el valor debe ser {'positivo' if not allow_zero else 'no negativo'}."
            )
        return result

    def _balance(self, db, product_id: int) -> float:
        row = db.execute(
            """SELECT COALESCE(SUM(quantity_delta),0) AS balance
               FROM demo_inventory_movements WHERE tenant_id=%s AND product_id=%s""",
            (self.tenant_id, product_id),
        ).fetchone()
        return float(row["balance"])

    def _seed(self, db) -> None:
        samples = [
            ("DEMO-001", "Arroz especial 5 lb", "Abarrotes", "bolsa", 20, 42, 4.85),
            ("DEMO-002", "Aceite vegetal 1 L", "Abarrotes", "unidad", 12, 8, 2.75),
            ("DEMO-003", "Leche entera 1 L", "Lácteos", "unidad", 18, 6, 1.45),
            ("DEMO-004", "Café molido 250 g", "Bebidas", "paquete", 10, 31, 3.25),
        ]
        for sku, name, category, unit, minimum, stock, price in samples:
            product_id = db.execute(
                """INSERT INTO demo_products
                   (tenant_id,sku,name,category,unit,min_stock)
                   VALUES(%s,%s,%s,%s,%s,%s) RETURNING id""",
                (self.tenant_id, sku, name, category, unit, minimum),
            ).fetchone()["id"]
            db.execute(
                """INSERT INTO demo_inventory_movements
                   (tenant_id,product_id,movement_type,quantity_delta,reason)
                   VALUES(%s,%s,'opening',%s,'Inventario inicial de demostración')""",
                (self.tenant_id, product_id, stock),
            )
            db.execute(
                """INSERT INTO demo_price_history(tenant_id,product_id,price,source)
                   VALUES(%s,%s,%s,'seed')""",
                (self.tenant_id, product_id, price),
            )

    def initialize(self) -> None:
        with self.connect() as db:
            count = db.execute(
                "SELECT COUNT(*) AS n FROM demo_products WHERE tenant_id=%s",
                (self.tenant_id,),
            ).fetchone()["n"]
            if not count:
                self._seed(db)

    def reset(self) -> None:
        with self.connect() as db:
            for table in (
                "demo_lot_movements", "demo_lots", "demo_import_errors",
                "demo_imports", "demo_sale_lines", "demo_sales",
                "demo_price_history", "demo_inventory_movements", "demo_products",
            ):
                db.execute(f"DELETE FROM {table} WHERE tenant_id=%s", (self.tenant_id,))
            self._seed(db)

    def list_products(self, search: str = "", *, include_inactive: bool = False) -> list[dict[str, Any]]:
        term = f"%{str(search).strip()}%"
        with self.connect() as db:
            rows = db.execute(
                """SELECT p.*, COALESCE(SUM(m.quantity_delta),0) AS stock,
                   (SELECT ph.price FROM demo_price_history ph
                    WHERE ph.tenant_id=p.tenant_id AND ph.product_id=p.id
                    ORDER BY ph.id DESC LIMIT 1) AS price
                   FROM demo_products p
                   LEFT JOIN demo_inventory_movements m
                     ON m.tenant_id=p.tenant_id AND m.product_id=p.id
                   WHERE p.tenant_id=%s AND (%s OR p.is_active=true)
                     AND (p.sku ILIKE %s OR p.name ILIKE %s OR p.category ILIKE %s)
                   GROUP BY p.id ORDER BY p.name""",
                (self.tenant_id, include_inactive, term, term, term),
            ).fetchall()
            return [dict(row) for row in rows]

    def create_product(self, sku: str, name: str, category: str = "", unit: str = "unidad",
                       *, initial_stock: float = 0, min_stock: float = 0, price: float = 0) -> int:
        sku, name = str(sku).strip(), str(name).strip()
        if not sku or not name:
            raise DemoStoreError("SKU y nombre son obligatorios.")
        stock = self._number(initial_stock, "Existencia")
        minimum = self._number(min_stock, "Stock mínimo")
        amount = self._number(price, "Precio")
        with self.connect() as db:
            try:
                product_id = db.execute(
                    """INSERT INTO demo_products(tenant_id,sku,name,category,unit,min_stock)
                       VALUES(%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (self.tenant_id, sku, name, str(category).strip(),
                     str(unit).strip() or "unidad", minimum),
                ).fetchone()["id"]
            except psycopg.IntegrityError as exc:
                raise DemoStoreError("Ya existe un producto con ese SKU.") from exc
            if stock:
                db.execute(
                    """INSERT INTO demo_inventory_movements
                       (tenant_id,product_id,movement_type,quantity_delta,reason)
                       VALUES(%s,%s,'opening',%s,'Existencia inicial')""",
                    (self.tenant_id, product_id, stock),
                )
            db.execute(
                """INSERT INTO demo_price_history(tenant_id,product_id,price,source)
                   VALUES(%s,%s,%s,'manual')""",
                (self.tenant_id, product_id, amount),
            )
            return int(product_id)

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
            changes["is_active"] = bool(changes["is_active"])
        columns = ", ".join(f"{key}=%s" for key in changes)
        with self.connect() as db:
            try:
                result = db.execute(
                    f"UPDATE demo_products SET {columns} WHERE tenant_id=%s AND id=%s",
                    (*changes.values(), self.tenant_id, int(product_id)),
                )
            except psycopg.IntegrityError as exc:
                raise DemoStoreError("Ya existe un producto con ese SKU.") from exc
            if result.rowcount != 1:
                raise DemoStoreError("Producto no encontrado.")

    def adjust_inventory(self, product_id: int, quantity_delta: float, reason: str) -> None:
        delta = self._number(abs(float(quantity_delta)), "Cantidad", allow_zero=False)
        delta = delta if float(quantity_delta) > 0 else -delta
        if not str(reason).strip():
            raise DemoStoreError("Indica el motivo del movimiento.")
        with self.connect() as db:
            product = db.execute(
                "SELECT 1 FROM demo_products WHERE tenant_id=%s AND id=%s AND is_active=true",
                (self.tenant_id, product_id),
            ).fetchone()
            if not product:
                raise DemoStoreError("Producto no encontrado o inactivo.")
            if self._balance(db, product_id) + delta < 0:
                raise DemoStoreError("La salida supera la existencia disponible.")
            db.execute(
                """INSERT INTO demo_inventory_movements
                   (tenant_id,product_id,movement_type,quantity_delta,reason)
                   VALUES(%s,%s,%s,%s,%s)""",
                (self.tenant_id, product_id, "in" if delta > 0 else "out",
                 delta, str(reason).strip()),
            )

    def set_price(self, product_id: int, price: float, source: str = "manual") -> None:
        amount = self._number(price, "Precio")
        with self.connect() as db:
            if not db.execute(
                "SELECT 1 FROM demo_products WHERE tenant_id=%s AND id=%s",
                (self.tenant_id, product_id),
            ).fetchone():
                raise DemoStoreError("Producto no encontrado.")
            db.execute(
                """INSERT INTO demo_price_history(tenant_id,product_id,price,source)
                   VALUES(%s,%s,%s,%s)""",
                (self.tenant_id, product_id, amount, str(source).strip() or "manual"),
            )

    def register_sale(self, lines: list[dict[str, Any]]) -> str:
        if not lines:
            raise DemoStoreError("Agrega al menos un producto a la venta.")
        normalized, total = [], 0.0
        with self.connect() as db:
            for line in lines:
                product_id = int(line["product_id"])
                quantity = self._number(line.get("quantity"), "Cantidad", allow_zero=False)
                product = db.execute(
                    """SELECT p.id,p.is_active,
                       (SELECT price FROM demo_price_history ph
                        WHERE ph.tenant_id=p.tenant_id AND ph.product_id=p.id
                        ORDER BY ph.id DESC LIMIT 1) AS price
                       FROM demo_products p WHERE p.tenant_id=%s AND p.id=%s FOR UPDATE""",
                    (self.tenant_id, product_id),
                ).fetchone()
                if not product or not product["is_active"]:
                    raise DemoStoreError("Uno de los productos no está disponible.")
                price = self._number(line.get("unit_price", product["price"] or 0), "Precio")
                if self._balance(db, product_id) < quantity:
                    raise DemoStoreError("Existencia insuficiente para completar la venta.")
                normalized.append((product_id, quantity, price))
                total += quantity * price
            ticket = f"DEMO-{os.urandom(5).hex().upper()}"
            sale_id = db.execute(
                """INSERT INTO demo_sales(tenant_id,ticket_number,total)
                   VALUES(%s,%s,%s) RETURNING id""",
                (self.tenant_id, ticket, round(total, 2)),
            ).fetchone()["id"]
            for product_id, quantity, price in normalized:
                db.execute(
                    """INSERT INTO demo_sale_lines
                       (tenant_id,sale_id,product_id,quantity,unit_price,line_total)
                       VALUES(%s,%s,%s,%s,%s,%s)""",
                    (self.tenant_id, sale_id, product_id, quantity, price,
                     round(quantity * price, 2)),
                )
                db.execute(
                    """INSERT INTO demo_inventory_movements
                       (tenant_id,product_id,movement_type,quantity_delta,reason)
                       VALUES(%s,%s,'sale',%s,%s)""",
                    (self.tenant_id, product_id, -quantity, f"Venta {sale_id}"),
                )
            return ticket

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
            import_id = db.execute(
                """INSERT INTO demo_imports(tenant_id,filename)
                   VALUES(%s,%s) RETURNING id""",
                (self.tenant_id, str(filename)[:240] or "productos.csv"),
            ).fetchone()["id"]
            for row_number, row in enumerate(rows, start=2):
                try:
                    with db.transaction():
                        sku = str(row.get("sku") or "").strip()
                        name = str(row.get("name") or "").strip()
                        if not sku or not name:
                            raise DemoStoreError("SKU y nombre son obligatorios.")
                        price = self._number(row.get("price"), "Precio")
                        stock = self._number(row.get("initial_stock"), "Existencia")
                        minimum = self._number(row.get("min_stock"), "Stock mínimo")
                        product_id = db.execute(
                            """INSERT INTO demo_products
                               (tenant_id,sku,name,category,unit,min_stock)
                               VALUES(%s,%s,%s,%s,%s,%s) RETURNING id""",
                            (self.tenant_id, sku, name, str(row.get("category") or "").strip(),
                             str(row.get("unit") or "unidad").strip() or "unidad", minimum),
                        ).fetchone()["id"]
                        if stock:
                            db.execute(
                                """INSERT INTO demo_inventory_movements
                                   (tenant_id,product_id,movement_type,quantity_delta,reason)
                                   VALUES(%s,%s,'opening',%s,'Importación CSV')""",
                                (self.tenant_id, product_id, stock),
                            )
                        db.execute(
                            """INSERT INTO demo_price_history(tenant_id,product_id,price,source)
                               VALUES(%s,%s,%s,'csv')""",
                            (self.tenant_id, product_id, price),
                        )
                    processed += 1
                except (DemoStoreError, psycopg.IntegrityError) as exc:
                    errors.append((row_number, str(exc) or "Fila no válida."))
            for row_number, message in errors:
                db.execute(
                    """INSERT INTO demo_import_errors(tenant_id,import_id,row_number,message)
                       VALUES(%s,%s,%s,%s)""",
                    (self.tenant_id, import_id, row_number, message),
                )
            db.execute(
                """UPDATE demo_imports SET processed_rows=%s,failed_rows=%s
                   WHERE tenant_id=%s AND id=%s""",
                (processed, len(errors), self.tenant_id, import_id),
            )
        return {"import_id": import_id, "processed": processed, "failed": len(errors),
                "errors": [{"row": row, "message": message} for row, message in errors]}

    def create_lot(self, product_id: int, lot_code: str, supplier: str,
                   received_on: str, expires_on: str, quantity: float) -> int:
        code = str(lot_code).strip()
        if not code:
            raise DemoStoreError("El código de lote es obligatorio.")
        try:
            received, expires = date.fromisoformat(str(received_on)), date.fromisoformat(str(expires_on))
        except ValueError:
            raise DemoStoreError("Las fechas del lote no son válidas.") from None
        if expires < received:
            raise DemoStoreError("El vencimiento no puede ser anterior a la recepción.")
        amount = self._number(quantity, "Cantidad recibida", allow_zero=False)
        with self.connect() as db:
            if not db.execute(
                "SELECT 1 FROM demo_products WHERE tenant_id=%s AND id=%s AND is_active=true",
                (self.tenant_id, product_id),
            ).fetchone():
                raise DemoStoreError("Producto no encontrado o inactivo.")
            try:
                lot_id = db.execute(
                    """INSERT INTO demo_lots
                       (tenant_id,product_id,lot_code,supplier,received_on,expires_on)
                       VALUES(%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (self.tenant_id, product_id, code, str(supplier).strip(),
                     received, expires),
                ).fetchone()["id"]
            except psycopg.IntegrityError as exc:
                raise DemoStoreError("Ya existe un lote con ese código.") from exc
            db.execute(
                """INSERT INTO demo_lot_movements
                   (tenant_id,lot_id,quantity_delta,movement_type,reason)
                   VALUES(%s,%s,%s,'received','Recepción inicial del lote')""",
                (self.tenant_id, lot_id, amount),
            )
            db.execute(
                """INSERT INTO demo_inventory_movements
                   (tenant_id,product_id,movement_type,quantity_delta,reason)
                   VALUES(%s,%s,'in',%s,%s)""",
                (self.tenant_id, product_id, amount, f"Recepción lote {code}"),
            )
            return int(lot_id)

    def move_lot(self, lot_id: int, quantity_delta: float, movement_type: str,
                 destination: str = "", reason: str = "") -> None:
        allowed = {"transfer_in", "transfer_out", "dispatch", "adjustment"}
        if movement_type not in allowed:
            raise DemoStoreError("Tipo de movimiento de lote no válido.")
        amount = self._number(abs(float(quantity_delta)), "Cantidad", allow_zero=False)
        delta = amount if float(quantity_delta) > 0 else -amount
        if movement_type in {"transfer_out", "dispatch"}:
            delta = -abs(delta)
        elif movement_type == "transfer_in":
            delta = abs(delta)
        if not str(reason).strip():
            raise DemoStoreError("Indica el motivo del movimiento.")
        with self.connect() as db:
            lot = db.execute(
                "SELECT product_id FROM demo_lots WHERE tenant_id=%s AND id=%s FOR UPDATE",
                (self.tenant_id, lot_id),
            ).fetchone()
            if not lot:
                raise DemoStoreError("Lote no encontrado.")
            balance = db.execute(
                """SELECT COALESCE(SUM(quantity_delta),0) AS balance
                   FROM demo_lot_movements WHERE tenant_id=%s AND lot_id=%s""",
                (self.tenant_id, lot_id),
            ).fetchone()["balance"]
            if float(balance) + delta < 0:
                raise DemoStoreError("El movimiento supera la existencia disponible del lote.")
            db.execute(
                """INSERT INTO demo_lot_movements
                   (tenant_id,lot_id,quantity_delta,movement_type,destination,reason)
                   VALUES(%s,%s,%s,%s,%s,%s)""",
                (self.tenant_id, lot_id, delta, movement_type,
                 str(destination).strip(), str(reason).strip()),
            )
            db.execute(
                """INSERT INTO demo_inventory_movements
                   (tenant_id,product_id,movement_type,quantity_delta,reason)
                   VALUES(%s,%s,%s,%s,%s)""",
                (self.tenant_id, lot["product_id"], "in" if delta > 0 else "out",
                 delta, f"Lote {lot_id}: {reason.strip()}"),
            )

    def list_lots(self) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                """SELECT l.*,p.sku,p.name,COALESCE(SUM(m.quantity_delta),0) AS balance
                   FROM demo_lots l JOIN demo_products p
                     ON p.tenant_id=l.tenant_id AND p.id=l.product_id
                   LEFT JOIN demo_lot_movements m
                     ON m.tenant_id=l.tenant_id AND m.lot_id=l.id
                   WHERE l.tenant_id=%s
                   GROUP BY l.id,p.sku,p.name ORDER BY l.expires_on,l.lot_code""",
                (self.tenant_id,),
            ).fetchall()
        today, result = date.today(), []
        for row in rows:
            item = dict(row)
            expiry = item["expires_on"]
            if isinstance(expiry, str):
                expiry = date.fromisoformat(expiry)
            item["status"] = "Vencido" if expiry < today else (
                "Por vencer" if (expiry - today).days <= 30 else "Vigente"
            )
            item["received_on"] = str(item["received_on"])
            item["expires_on"] = str(item["expires_on"])
            result.append(item)
        return result

    def dashboard_summary(self) -> dict[str, Any]:
        with self.connect() as db:
            products = db.execute(
                """SELECT COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE stock<=min_stock) AS low_stock
                   FROM (SELECT p.id,p.min_stock,COALESCE(SUM(m.quantity_delta),0) AS stock
                         FROM demo_products p LEFT JOIN demo_inventory_movements m
                           ON m.tenant_id=p.tenant_id AND m.product_id=p.id
                         WHERE p.tenant_id=%s AND p.is_active=true GROUP BY p.id) q""",
                (self.tenant_id,),
            ).fetchone()
            sales = db.execute(
                """SELECT COUNT(*) AS tickets,COALESCE(SUM(total),0) AS revenue
                   FROM demo_sales WHERE tenant_id=%s""",
                (self.tenant_id,),
            ).fetchone()
            return {"products": int(products["total"] or 0),
                    "low_stock": int(products["low_stock"] or 0),
                    "tickets": int(sales["tickets"] or 0),
                    "revenue": float(sales["revenue"] or 0)}

    def list_sales(self) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                """SELECT s.id,s.ticket_number,s.total,s.created_at,COUNT(l.id) AS line_count
                   FROM demo_sales s LEFT JOIN demo_sale_lines l
                     ON l.tenant_id=s.tenant_id AND l.sale_id=s.id
                   WHERE s.tenant_id=%s GROUP BY s.id ORDER BY s.id DESC""",
                (self.tenant_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    def list_movements(self, limit: int = 500) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                """SELECT m.*,p.sku,p.name FROM demo_inventory_movements m
                   JOIN demo_products p ON p.tenant_id=m.tenant_id AND p.id=m.product_id
                   WHERE m.tenant_id=%s ORDER BY m.id DESC LIMIT %s""",
                (self.tenant_id, max(1, min(int(limit), 2000))),
            ).fetchall()
            return [dict(row) for row in rows]
