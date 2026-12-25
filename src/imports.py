"""Permission-aware CSV imports for PRI customer workspaces.

Files are processed in memory and are not retained in object storage.
Every database operation uses the authenticated Supabase client and RLS.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from hashlib import sha256
import csv
import re
import unicodedata
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from io import BytesIO, StringIO
from typing import Any

import pandas as pd
import streamlit as st

from src.pri_ai_core.security import has_permission


MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_ROWS = 10_000
BATCH_SIZE = 100

IMPORT_HISTORY_LIMIT = 100


IMPORT_TYPES = {
    "products": {
        "label": "Catálogo unificado de productos",
        "permission": "products.create",
        "required": {"name"},
        "description": "Una sola fila por producto: nombre, SKU/código de barras, marca, categoría, unidad, precio de venta y existencias (estos dos últimos son opcionales). SKU puede quedar vacío; no se permiten duplicados.",
    },
    "daily_sales": {
        "label": "Ventas diarias por producto",
        "permission": "sales.create",
        "required": {"sku", "sale_date", "quantity_sold", "total_amount"},
        "description": "Una fila por producto y día. No sobrescribe registros existentes.",
    },
    "inventory": {
        "label": "Existencias de inventario",
        "permission": "inventory.update",
        "required": {"sku", "stock_quantity"},
        "description": "Actualiza la existencia por SKU. minimum_stock es opcional.",
    },
    "individual_sales": {
        "label": "Ventas individuales (tickets)",
        "permission": "sales.create",
        "required": {"external_id", "sold_at", "sku", "quantity", "unit_price"},
        "description": "Una fila por producto vendido. Las filas con el mismo ticket se guardan juntas en una transacción.",
    },
    "prices": {
        "label": "Historial de precios",
        "permission": "prices.create",
        "required": {"sku", "price"},
        "description": "Agrega registros al historial de precios; no modifica precios anteriores.",
    },
}

HEADER_ALIASES = {
    "producto": "name",
    "nombre": "name",
    "nombre_del_producto": "name",
    "nombre_producto": "name",
    "nombre_del_articulo": "name",
    "codigo": "sku",
    "codigo_producto": "sku",
    "codigo_de_producto": "sku",
    "codigo_articulo": "sku",
    "cod_producto": "sku",
    "cod_articulo": "sku",
    "codigo_barras": "barcode",
    "codigo_de_barras": "barcode",
    "marca": "brand",
    "categoria": "category",
    "unidad": "unit",
    "fecha": "sale_date",
    "fecha_venta": "sale_date",
    "fecha_de_venta": "sale_date",
    "cantidad": "quantity_sold",
    "unidades": "quantity_sold",
    "unidades_vendidas": "quantity_sold",
    "ventas": "total_amount",
    "monto": "total_amount",
    "monto_total": "total_amount",
    "importe_total": "total_amount",
    "total": "total_amount",
    "existencia": "stock_quantity",
    "existencia_actual": "stock_quantity",
    "stock_actual": "stock_quantity",
    "stock": "stock_quantity",
    "stock_minimo": "minimum_stock",
    "precio": "price",
    "precio_venta": "price",
    "precio_de_venta": "price",
    "pvp": "price",
    "existencias": "stock_quantity",
    "cantidad_en_stock": "stock_quantity",
    "origen": "source",
    "ticket": "external_id",
    "factura": "external_id",
    "numero_ticket": "external_id",
    "numero_de_ticket": "external_id",
    "id_factura": "external_id",
    "numero_factura": "external_id",
    "id_ticket": "external_id",
    "numero_documento": "external_id",
    "numero_de_documento": "external_id",
    "id_transaccion": "external_id",
    "fecha_hora": "sold_at",
    "fecha_y_hora": "sold_at",
    "fecha_venta_hora": "sold_at",
    "fecha_hora_venta": "sold_at",
    "cantidad_vendida": "quantity",
    "precio_unitario": "unit_price",
    "descuento": "discount",
}


def normalize_headers(columns: list[Any]) -> list[str]:
    """Normalize Spanish/common CSV headers to the canonical PRI names."""
    normalized = []
    for column in columns:
        value = unicodedata.normalize("NFKD", str(column).strip().casefold())
        value = "".join(char for char in value if not unicodedata.combining(char))
        value = re.sub(r"[\s-]+", "_", value)
        value = re.sub(r"_+", "_", value).strip("_")
        normalized.append(HEADER_ALIASES.get(value, value))
    if len(normalized) != len(set(normalized)):
        raise ValueError("El archivo contiene columnas duplicadas después de normalizar encabezados.")
    return normalized


def _parse_import_upload(uploaded) -> pd.DataFrame:
    """Parse CSV/XLSX/XLS/PDF into the same canonical frame used by CSV imports."""
    from pathlib import PurePath

    suffix = PurePath(str(uploaded.name)).suffix.casefold()
    raw = uploaded.getvalue()
    if not raw:
        raise ValueError("El archivo está vacío.")
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError("El archivo supera el límite de 10 MB.")
    if suffix == ".csv":
        return parse_csv_bytes(raw)
    if suffix in {".xlsx", ".xls"}:
        try:
            frame = pd.read_excel(BytesIO(raw), dtype=str)
        except ImportError as error:
            raise ValueError("Falta el motor Excel requerido (openpyxl para XLSX o xlrd para XLS).") from error
        except Exception as error:
            raise ValueError("No se pudo leer la primera hoja del libro Excel.") from error
    elif suffix == ".pdf":
        from src.integration_center import _read_upload
        frame = _read_upload(uploaded)
    else:
        raise ValueError("Formato no admitido. Usa CSV, XLSX, XLS o PDF.")
    if frame.empty:
        raise ValueError("El documento no contiene filas de datos.")
    if len(frame) > MAX_ROWS:
        raise ValueError(f"El archivo supera el límite de {MAX_ROWS:,} filas.")
    frame.columns = normalize_headers(list(frame.columns))
    return frame


def parse_csv_bytes(content: bytes) -> pd.DataFrame:
    """Parse a bounded CSV payload and reject duplicate source headers before pandas mangles them."""
    if not isinstance(content, bytes) or not content:
        raise ValueError("El archivo está vacío.")
    if len(content) > MAX_FILE_BYTES:
        raise ValueError("El archivo supera el límite de 10 MB.")

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = content.decode("latin-1")
        except Exception as error:
            raise ValueError("No se pudo interpretar el archivo CSV.") from error

    try:
        # Inspect the original header first. pandas renames exact duplicate CSV
        # headers (for example, sku,sku -> sku,sku.1), which would otherwise hide
        # a source ambiguity from normalize_headers().
        try:
            dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        raw_headers = next(csv.reader(StringIO(text), dialect))
        normalize_headers(raw_headers)

        frame = pd.read_csv(
            StringIO(text),
            sep=dialect.delimiter,
            engine="python",
            quotechar=dialect.quotechar,
            escapechar=dialect.escapechar,
            doublequote=dialect.doublequote,
            skipinitialspace=dialect.skipinitialspace,
            dtype=str,
            keep_default_na=False,
        )
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("No se pudo interpretar el archivo CSV.") from error

    if frame.empty:
        raise ValueError("El CSV no contiene filas.")
    if len(frame) > MAX_ROWS:
        raise ValueError(f"El archivo supera el límite de {MAX_ROWS:,} filas.")
    frame.columns = normalize_headers(list(frame.columns))
    return frame


def _decimal(value: Any, field: str, *, allow_zero: bool = True) -> Decimal:
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{field} debe ser numérico.") from None
    if not number.is_finite() or number < 0 or (not allow_zero and number == 0):
        comparator = "mayor que cero" if not allow_zero else "cero o mayor"
        raise ValueError(f"{field} debe ser {comparator}.")
    if number > Decimal("999999999999.9999"):
        raise ValueError(f"{field} supera el máximo permitido.")
    return number


def validate_import_row(import_type: str, row: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize one canonical CSV row."""
    if import_type not in IMPORT_TYPES:
        raise ValueError("Tipo de importación no soportado.")
    required = IMPORT_TYPES[import_type]["required"]
    missing = [field for field in required if not str(row.get(field, "")).strip()]
    if missing:
        raise ValueError("Faltan campos obligatorios: " + ", ".join(sorted(missing)))

    if import_type == "products":
        name = str(row.get("name", "")).strip()
        if len(name) > 240:
            raise ValueError("El nombre del producto supera 240 caracteres.")
        result = {"name": name}
        for field in ("sku", "barcode", "brand", "category", "unit"):
            value = str(row.get(field, "")).strip() or None
            if value and len(value) > 160:
                raise ValueError(f"El campo {field} supera 160 caracteres.")
            result[field] = value
        raw_price = str(row.get("price", "")).strip()
        price_value = _decimal(raw_price, "price", allow_zero=False) if raw_price else None
        if price_value is not None and price_value != price_value.quantize(Decimal("0.01")):
            raise ValueError("price admite máximo 2 decimales.")
        result["price"] = str(price_value) if price_value is not None else None
        raw_stock = str(row.get("stock_quantity", "")).strip()
        raw_minimum = str(row.get("minimum_stock", "")).strip()
        stock_value = _decimal(raw_stock, "stock_quantity") if raw_stock else None
        minimum_value = _decimal(raw_minimum, "minimum_stock") if raw_minimum else None
        if stock_value is not None and stock_value != stock_value.quantize(Decimal("0.001")):
            raise ValueError("stock_quantity admite máximo 3 decimales.")
        if minimum_value is not None and minimum_value != minimum_value.quantize(Decimal("0.001")):
            raise ValueError("minimum_stock admite máximo 3 decimales.")
        result["stock_quantity"] = str(stock_value) if stock_value is not None else None
        result["minimum_stock"] = str(minimum_value) if minimum_value is not None else None
        if result["minimum_stock"] is not None and result["stock_quantity"] is None:
            raise ValueError("stock_quantity es obligatorio cuando se informa minimum_stock.")
        return result

    sku = str(row.get("sku", "")).strip()
    if not sku or len(sku) > 160:
        raise ValueError("El SKU es obligatorio y debe tener máximo 160 caracteres.")

    if import_type == "individual_sales":
        external_id = str(row["external_id"]).strip()
        if not external_id or len(external_id) > 160:
            raise ValueError("external_id es obligatorio y debe tener máximo 160 caracteres.")
        try:
            raw_sold_at = str(row["sold_at"]).strip()
            # Require an unambiguous ISO 8601 calendar timestamp. Naive timestamps
            # are interpreted as Panama local time; explicit offsets are preserved.
            if not re.fullmatch(
                r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}"
                r"(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})?",
                raw_sold_at,
            ):
                raise ValueError("Timestamp fuera del formato ISO 8601.")
            sold_at_value = datetime.fromisoformat(
                raw_sold_at[:-1] + "+00:00" if raw_sold_at.endswith("Z") else raw_sold_at
            )
            if sold_at_value.tzinfo is None:
                sold_at_value = sold_at_value.replace(tzinfo=ZoneInfo("America/Panama"))
            sold_at = sold_at_value.isoformat()
        except Exception:
            raise ValueError(
                "sold_at debe usar fecha y hora ISO 8601 (YYYY-MM-DDTHH:MM:SS), "
                "con zona horaria opcional."
            ) from None
        quantity = _decimal(row["quantity"], "quantity", allow_zero=False)
        unit_price = _decimal(row["unit_price"], "unit_price")
        discount = _decimal(row.get("discount") or "0", "discount")
        if discount > quantity * unit_price:
            raise ValueError("discount no puede superar el importe bruto de la línea.")
        return {
            "external_id": external_id,
            "sold_at": sold_at,
            "sku": sku,
            "quantity": str(quantity),
            "unit_price": str(unit_price),
            "discount": str(discount),
        }

    if import_type == "daily_sales":
        try:
            raw_sale_date = str(row["sale_date"]).strip()
            if (
                len(raw_sale_date) != 10
                or raw_sale_date[4] != "-"
                or raw_sale_date[7] != "-"
                or not (
                    all("0" <= char <= "9" for char in raw_sale_date[:4])
                    and all("0" <= char <= "9" for char in raw_sale_date[5:7])
                    and all("0" <= char <= "9" for char in raw_sale_date[8:10])
                )
            ):
                raise ValueError("Fecha fuera del formato de calendario YYYY-MM-DD.")
            sale_date = date.fromisoformat(raw_sale_date)
        except Exception:
            raise ValueError("sale_date debe usar el formato exacto YYYY-MM-DD.") from None
        return {
            "sku": sku,
            "sale_date": sale_date.isoformat(),
            "quantity_sold": str(_decimal(row["quantity_sold"], "quantity_sold")),
            "total_amount": str(_decimal(row["total_amount"], "total_amount")),
        }

    if import_type == "inventory":
        return {
            "sku": sku,
            "stock_quantity": str(_decimal(row["stock_quantity"], "stock_quantity")),
            "minimum_stock": str(_decimal(row.get("minimum_stock") or "0", "minimum_stock")),
        }

    return {
        "sku": sku,
        "price": str(_decimal(row["price"], "price", allow_zero=False)),
        "source": str(row.get("source") or "csv").strip()[:80] or "csv",
    }

def _deduplicate_valid_rows(
    import_type: str,
    valid: list[dict],
) -> tuple[list[dict], list[dict]]:
    """Reject repeated business keys inside one file, preserving the first row."""
    if import_type == "products":
        seen_skus: set[str] = set()
        seen_barcodes: set[str] = set()
        unique: list[dict] = []
        errors: list[dict] = []
        for record in valid:
            values = record["values"]
            sku = str(values.get("sku") or "").strip().casefold()
            barcode = _normalize_barcode(values.get("barcode"))
            if sku and sku in seen_skus:
                errors.append({"row": record["row_number"], "error": "SKU duplicado dentro del archivo; se conserva la primera aparición."})
                continue
            if barcode and barcode in seen_barcodes:
                errors.append({"row": record["row_number"], "error": "Código de barras duplicado dentro del archivo; se conserva la primera aparición."})
                continue
            if sku:
                seen_skus.add(sku)
            if barcode:
                seen_barcodes.add(barcode)
            unique.append(record)
        return unique, errors
    elif import_type == "daily_sales":
        key_fields = ("sku", "sale_date")
    elif import_type == "inventory":
        key_fields = ("sku",)
    elif import_type == "individual_sales":
        # Multiple product lines per ticket are expected and must be preserved.
        return valid, []
    else:
        # Multiple price observations for the same product are legitimate history.
        return valid, []

    seen: set[tuple[str, ...]] = set()
    unique: list[dict] = []
    errors: list[dict] = []
    for record in valid:
        values = record["values"]
        raw_key = tuple(str(values.get(field) or "").strip().casefold() for field in key_fields)
        # Products without SKU are allowed by the current catalog contract.
        if import_type == "products" and not raw_key[0]:
            unique.append(record)
            continue
        if raw_key in seen:
            errors.append({
                "row": record["row_number"],
                "error": "Registro duplicado dentro del archivo; se conserva la primera aparición.",
            })
            continue
        seen.add(raw_key)
        unique.append(record)
    return unique, errors


def validate_dataframe(import_type: str, frame: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    """Return valid normalized rows and row-numbered validation errors."""
    if import_type not in IMPORT_TYPES:
        raise ValueError("Tipo de importación no soportado.")
    missing = IMPORT_TYPES[import_type]["required"] - set(frame.columns)
    if missing:
        raise ValueError("Faltan columnas requeridas: " + ", ".join(sorted(missing)))
    valid: list[dict] = []
    errors: list[dict] = []
    invalid_ticket_ids: set[str] = set()
    unidentified_invalid_ticket = False
    for index, row in frame.iterrows():
        row_number = int(index) + 2
        try:
            valid.append({
                "row_number": row_number,
                "values": validate_import_row(import_type, row.to_dict()),
            })
        except ValueError as error:
            errors.append({"row": row_number, "error": str(error)})
            if import_type == "individual_sales":
                external_id = str(row.get("external_id", "")).strip()
                if external_id and len(external_id) <= 160:
                    invalid_ticket_ids.add(external_id)
                else:
                    # Without a trustworthy ticket key, no other row can be
                    # proven independent of the malformed line.
                    unidentified_invalid_ticket = True

    if import_type == "individual_sales" and errors:
        if unidentified_invalid_ticket:
            blocked_count = len(valid)
            blocked_source_rows = [record["row_number"] for record in valid]
            valid = []
            if blocked_count:
                errors.append({
                    "row": 0,
                    "source_rows": blocked_source_rows,
                    "rows_failed": blocked_count,
                    "error": (
                        "Se bloqueó el archivo completo: una fila inválida no permite "
                        "identificar con seguridad su ticket. Ningún ticket fue importado."
                    ),
                })
        elif invalid_ticket_ids:
            retained = []
            blocked_by_ticket: dict[str, int] = {}
            blocked_source_rows: dict[str, list[int]] = {}
            for record in valid:
                ticket_id = record["values"]["external_id"]
                if ticket_id in invalid_ticket_ids:
                    blocked_by_ticket[ticket_id] = blocked_by_ticket.get(ticket_id, 0) + 1
                    blocked_source_rows.setdefault(ticket_id, []).append(record["row_number"])
                else:
                    retained.append(record)
            valid = retained
            for ticket_id, blocked_rows in blocked_by_ticket.items():
                errors.append({
                    "row": 0,
                    "source_rows": blocked_source_rows.get(ticket_id, []),
                    "rows_failed": blocked_rows,
                    "error": (
                        f"Se bloqueó el ticket {ticket_id}: al menos una de sus líneas "
                        "no pasó la validación. No se guardó ninguna línea de ese ticket."
                    ),
                })

    valid, duplicate_errors = _deduplicate_valid_rows(import_type, valid)
    errors.extend(duplicate_errors)
    return valid, errors


def _chunk(items: list[dict], size: int = BATCH_SIZE):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def _reconcile_rpc_outcome(
    supabase, import_id: int, source_row_numbers: list[int],
    expected_table: str,
) -> str:
    """Resolve an RPC response loss from committed row provenance only.

    Missing/unreadable provenance is ambiguous, never proof of rollback.
    """
    row_numbers = sorted({int(number) for number in source_row_numbers})
    if not row_numbers:
        return "unknown"
    rows: list[dict] = []
    try:
        for row_number in row_numbers:
            response = (
                supabase.table("csv_import_rows")
                .select("source_row_number,status,target_table,target_record_id")
                .eq("import_id", int(import_id))
                .eq("source_row_number", row_number)
                .execute()
            )
            data = getattr(response, "data", None)
            if isinstance(data, dict):
                data = [data]
            matches = data if isinstance(data, list) else []
            if len(matches) != 1 or not isinstance(matches[0], dict):
                return "unknown"
            rows.append(matches[0])
    except Exception:
        return "unknown"

    if all(
        row.get("status") == "committed"
        and row.get("target_table") == expected_table
        and isinstance(row.get("target_record_id"), int)
        and row["target_record_id"] > 0
        for row in rows
    ):
        if expected_table == "sales":
            target_ids = {row["target_record_id"] for row in rows}
            return "committed" if len(target_ids) == 1 else "unknown"
        return "committed"
    if all(row.get("status") == "rejected" for row in rows):
        return "rejected"
    return "unknown"


def _write_individual_sales(supabase, import_id: int, branch_id: int, records: list[dict],
                            product_by_sku: dict[str, int]) -> tuple[int, list[dict]]:
    """Persist each ticket and all its lines through one atomic database RPC."""
    grouped: dict[str, list[dict]] = {}
    for record in records:
        grouped.setdefault(record["values"]["external_id"], []).append(record)

    processed = 0
    errors: list[dict] = []
    for external_id, ticket_rows in grouped.items():
        sold_at_values = {row["values"]["sold_at"] for row in ticket_rows}
        if len(sold_at_values) != 1:
            errors.append({
                "row": ticket_rows[0]["row_number"],
                "error": f"El ticket {external_id} contiene distintas fechas u horas de venta; no se importó.",
                "rows_failed": len(ticket_rows),
                "source_rows": [row["row_number"] for row in ticket_rows],
            })
            continue

        items = []
        missing_skus = []
        for record in ticket_rows:
            values = record["values"]
            product_id = product_by_sku.get(values["sku"].casefold())
            if product_id is None:
                missing_skus.append(values["sku"])
                continue
            items.append({
                "product_id": product_id,
                "quantity": values["quantity"],
                "unit_price": values["unit_price"],
                "discount": values["discount"],
                "source_row_number": int(record["row_number"]),
            })
        if missing_skus:
            errors.append({
                "row": ticket_rows[0]["row_number"],
                "error": f"Ticket {external_id} no importado; SKU no encontrado en esta sucursal: {', '.join(sorted(set(missing_skus)))}.",
                "rows_failed": len(ticket_rows),
                "source_rows": [row["row_number"] for row in ticket_rows],
            })
            continue

        try:
            response = supabase.rpc("pri_import_sale_with_provenance", {
                "p_import_id": int(import_id),
                "p_supermarket_id": int(branch_id),
                "p_external_id": external_id,
                "p_sold_at": next(iter(sold_at_values)),
                "p_source": "csv",
                "p_items": items,
            }).execute()
            data = getattr(response, "data", None)
            if isinstance(data, list) and data:
                data = data[0]
            if (
                not isinstance(data, dict)
                or not isinstance(data.get("sale_id"), int)
                or data.get("sale_id") <= 0
                or data.get("provenance_rows") != len(ticket_rows)
            ):
                raise RuntimeError("La función de importación devolvió una respuesta no válida.")
            # Identical external tickets are linked to the existing sale;
            # changed payloads are rejected by the database RPC.
            processed += len(ticket_rows)
        except Exception:
            outcome = _reconcile_rpc_outcome(
                supabase, import_id,
                [row["row_number"] for row in ticket_rows], "sales",
            )
            if outcome == "committed":
                processed += len(ticket_rows)
            else:
                errors.append({
                    "row": ticket_rows[0]["row_number"],
                    "error": (
                        f"No se pudo confirmar el resultado del ticket {external_id}; "
                        "PRI lo mantiene bloqueado para conciliación."
                        if outcome == "unknown"
                        else f"El ticket {external_id} fue rechazado y no se confirmó su escritura."
                    ),
                    "rows_failed": len(ticket_rows),
                    "source_rows": [row["row_number"] for row in ticket_rows],
                    "outcome_unknown": outcome == "unknown",
                })
    return processed, errors


def _write_products_with_provenance(
    supabase, import_id: int, branch_id: int, records: list[dict],
    product_by_sku: dict[str, int],
) -> tuple[int, list[dict]]:
    """Persist product rows and their import provenance atomically."""
    processed = 0
    errors: list[dict] = []
    for record in records:
        values = record["values"]
        sku = str(values.get("sku") or "").strip()
        if sku and sku.casefold() in product_by_sku:
            errors.append({"row": record["row_number"],
                "error": f"El SKU {sku} ya existe en esta sucursal; no se permiten variantes que solo difieran en mayúsculas/minúsculas."})
            continue
        try:
            response = supabase.rpc("pri_import_product_catalog_row", {
                "p_import_id": int(import_id), "p_supermarket_id": int(branch_id),
                "p_source_row_number": int(record["row_number"]),
                "p_name": values["name"], "p_sku": values.get("sku"),
                "p_barcode": values.get("barcode"), "p_brand": values.get("brand"),
                "p_category": values.get("category"), "p_unit": values.get("unit"),
                "p_price": values.get("price"),
                "p_stock_quantity": values.get("stock_quantity"),
                "p_minimum_stock": values.get("minimum_stock"),
            }).execute()
            data = getattr(response, "data", None)
            if isinstance(data, list) and data:
                data = data[0]
            if not isinstance(data, dict) or data.get("accepted") is not True:
                raise RuntimeError("Respuesta no válida del RPC de productos.")
            processed += 1
        except Exception:
            outcome = _reconcile_rpc_outcome(
                supabase, import_id, [record["row_number"]], "products"
            )
            if outcome == "committed":
                processed += 1
            else:
                errors.append({
                    "row": record["row_number"],
                    "error": (
                        "No se pudo confirmar el resultado del producto; "
                        "queda bloqueado para conciliación."
                        if outcome == "unknown"
                        else "El producto fue rechazado y no se confirmó su escritura."
                    ),
                    "outcome_unknown": outcome == "unknown",
                })
    return processed, errors


def _write_daily_sales_with_provenance(
    supabase, import_id: int, branch_id: int,
    records: list[dict], product_by_sku: dict[str, int],
) -> tuple[int, list[dict]]:
    """Persist each daily-sales fact and immutable import snapshot atomically."""
    processed = 0
    errors: list[dict] = []
    for record in records:
        values = record["values"]
        product_id = product_by_sku.get(values["sku"].casefold())
        if product_id is None:
            errors.append({
                "row": record["row_number"],
                "error": f"SKU no encontrado en esta sucursal: {values['sku']}",
            })
            continue
        try:
            response = supabase.rpc("pri_import_daily_sales_observation", {
                "p_import_id": int(import_id),
                "p_supermarket_id": int(branch_id),
                "p_product_id": int(product_id),
                "p_sale_date": values["sale_date"],
                "p_quantity_sold": values["quantity_sold"],
                "p_total_amount": values["total_amount"],
                "p_source_row_number": int(record["row_number"]),
            }).execute()
            data = getattr(response, "data", None)
            if isinstance(data, list) and data:
                data = data[0]
            if not isinstance(data, dict) or data.get("accepted") is not True:
                raise RuntimeError("La función de importación devolvió una respuesta no válida.")
            processed += 1
        except Exception:
            outcome = _reconcile_rpc_outcome(
                supabase, import_id, [record["row_number"]], "daily_sales"
            )
            if outcome == "committed":
                processed += 1
            else:
                errors.append({
                    "row": record["row_number"],
                    "error": (
                        "No se pudo confirmar el resultado de la venta diaria; "
                        "queda bloqueada para conciliación."
                        if outcome == "unknown"
                        else "La venta diaria fue rechazada y no se confirmó su escritura."
                    ),
                    "outcome_unknown": outcome == "unknown",
                })
    return processed, errors

def _write_inventory_with_provenance(
    supabase, import_id: int, branch_id: int,
    records: list[dict], product_by_sku: dict[str, int],
) -> tuple[int, list[dict]]:
    """Apply absolute stock snapshots as atomic, idempotent ledger adjustments."""
    processed = 0
    errors: list[dict] = []
    for record in records:
        values = record["values"]
        product_id = product_by_sku.get(values["sku"].casefold())
        if product_id is None:
            errors.append({
                "row": record["row_number"],
                "error": f"SKU no encontrado en esta sucursal: {values['sku']}",
            })
            continue
        try:
            response = supabase.rpc("pri_import_inventory_snapshot", {
                "p_import_id": int(import_id),
                "p_supermarket_id": int(branch_id),
                "p_product_id": int(product_id),
                "p_stock_quantity": values["stock_quantity"],
                "p_minimum_stock": values["minimum_stock"],
                "p_source_row_number": int(record["row_number"]),
            }).execute()
            data = getattr(response, "data", None)
            if isinstance(data, list) and data:
                data = data[0]
            if not isinstance(data, dict) or data.get("accepted") is not True:
                raise RuntimeError("Respuesta no válida del RPC de inventario.")
            processed += 1
        except Exception:
            outcome = _reconcile_rpc_outcome(
                supabase, import_id, [record["row_number"]], "inventory"
            )
            if outcome == "committed":
                processed += 1
            else:
                errors.append({
                    "row": record["row_number"],
                    "error": (
                        "No se pudo confirmar el resultado del inventario; "
                        "queda bloqueado para conciliación."
                        if outcome == "unknown"
                        else "El ajuste de inventario fue rechazado y no se confirmó su escritura."
                    ),
                    "outcome_unknown": outcome == "unknown",
                })
    return processed, errors


def _write_prices_with_provenance(
    supabase, import_id: int, branch_id: int,
    records: list[dict], product_by_sku: dict[str, int],
) -> tuple[int, list[dict]]:
    """Append immutable price observations with durable source-row provenance."""
    processed = 0
    errors: list[dict] = []
    for record in records:
        values = record["values"]
        product_id = product_by_sku.get(values["sku"].casefold())
        if product_id is None:
            errors.append({
                "row": record["row_number"],
                "error": f"SKU no encontrado en esta sucursal: {values['sku']}",
            })
            continue
        try:
            response = supabase.rpc("pri_import_price_with_provenance", {
                "p_import_id": int(import_id),
                "p_supermarket_id": int(branch_id),
                "p_product_id": int(product_id),
                "p_price": values["price"],
                "p_source": values.get("source") or "csv",
                "p_source_row_number": int(record["row_number"]),
            }).execute()
            data = getattr(response, "data", None)
            if isinstance(data, list) and data:
                data = data[0]
            if not isinstance(data, dict) or data.get("accepted") is not True:
                raise RuntimeError("Respuesta no válida del RPC de precios.")
            processed += 1
        except Exception:
            outcome = _reconcile_rpc_outcome(
                supabase, import_id, [record["row_number"]], "price_history"
            )
            if outcome == "committed":
                processed += 1
            else:
                errors.append({
                    "row": record["row_number"],
                    "error": (
                        "No se pudo confirmar el resultado del precio; "
                        "queda bloqueado para conciliación."
                        if outcome == "unknown"
                        else "El precio fue rechazado y no se confirmó su escritura."
                    ),
                    "outcome_unknown": outcome == "unknown",
                })
    return processed, errors


def _write_records(
    supabase, import_type: str, branch_id: int,
    records: list[dict], product_by_sku: dict[str, int],
    import_id: int | None = None,
) -> tuple[int, list[dict]]:
    """Write batches, falling back to individual rows to isolate failures."""
    if import_type == "products":
        if import_id is None:
            raise ValueError("La importación de productos requiere un identificador de procedencia.")
        return _write_products_with_provenance(supabase, import_id, branch_id, records, product_by_sku)
    if import_type == "daily_sales":
        if import_id is None:
            raise ValueError("La importación diaria requiere un identificador de procedencia.")
        return _write_daily_sales_with_provenance(
            supabase, import_id, branch_id, records, product_by_sku
        )
    if import_type == "inventory":
        if import_id is None:
            raise ValueError("La importación de inventario requiere un identificador de procedencia.")
        return _write_inventory_with_provenance(
            supabase, import_id, branch_id, records, product_by_sku
        )
    if import_type == "prices":
        if import_id is None:
            raise ValueError("La importación de precios requiere un identificador de procedencia.")
        return _write_prices_with_provenance(
            supabase, import_id, branch_id, records, product_by_sku
        )
    table_by_type = {
        "products": "products",
        "daily_sales": "daily_sales",
        "inventory": "inventory",
        "prices": "price_history",
    }
    if import_type == "individual_sales":
        if import_id is None:
            raise ValueError("La importación de ventas individuales requiere un identificador de procedencia.")
        return _write_individual_sales(
            supabase, import_id, branch_id, records, product_by_sku
        )
    table = table_by_type[import_type]
    processed = 0
    errors: list[dict] = []

    for batch in _chunk(records):
        payloads = []
        payload_rows = []
        for record in batch:
            values = record["values"]
            if import_type == "products":
                sku = str(values.get("sku") or "").strip()
                if sku and sku.casefold() in product_by_sku:
                    errors.append({
                        "row": record["row_number"],
                        "error": (
                            f"El SKU {sku} ya existe en esta sucursal; "
                            "no se permiten variantes que solo difieran en mayúsculas/minúsculas."
                        ),
                    })
                    continue
                payload = {"supermarket_id": branch_id, **values}
            else:
                product_id = product_by_sku.get(values["sku"].casefold())
                if product_id is None:
                    errors.append({
                        "row": record["row_number"],
                        "error": f"SKU no encontrado en esta sucursal: {values['sku']}",
                    })
                    continue
                payload = {
                    "supermarket_id": branch_id,
                    "product_id": product_id,
                }
                if import_type == "daily_sales":
                    payload.update({
                        "sale_date": values["sale_date"],
                        "quantity_sold": values["quantity_sold"],
                        "total_amount": values["total_amount"],
                        "source": "csv",
                    })
                elif import_type == "inventory":
                    payload.update({
                        "stock_quantity": values["stock_quantity"],
                        "minimum_stock": values["minimum_stock"],
                    })
                else:
                    payload.update({
                        "price": values["price"],
                        "source": values["source"],
                    })
            payloads.append(payload)
            payload_rows.append(record["row_number"])

        if not payloads:
            continue
        try:
            if import_type == "inventory":
                (
                    supabase.table(table)
                    .upsert(payloads, on_conflict="supermarket_id,product_id")
                    .execute()
                )
            else:
                supabase.table(table).insert(payloads).execute()
            processed += len(payloads)
        except Exception:
            # A duplicate or invalid row must not discard all otherwise valid rows.
            for payload, row_number in zip(payloads, payload_rows):
                try:
                    if import_type == "inventory":
                        (
                            supabase.table(table)
                            .upsert(
                                payload,
                                on_conflict="supermarket_id,product_id",
                            )
                            .execute()
                        )
                    else:
                        supabase.table(table).insert(payload).execute()
                    processed += 1
                except Exception:
                    errors.append({
                        "row": row_number,
                        "error": "No se pudo guardar esta fila; revisa duplicados y restricciones.",
                    })
    return processed, errors


def _normalize_barcode(value: Any) -> str:
    """Normalize barcode identity using ASCII whitespace removal and lowercase."""
    return re.sub(r"[ \t\n\r\f\v]+", "", str(value or "")).lower()


def _load_product_barcodes(supabase, branch_id: int) -> set[str]:
    """Load normalized non-empty barcodes already used in one branch."""
    page_size = 1000
    offset = 0
    result: set[str] = set()
    while True:
        response = (
            supabase.table("products")
            .select("id, barcode")
            .eq("supermarket_id", branch_id)
            .order("id")
            .range(offset, offset + page_size - 1)
            .execute()
        )
        items = response.data or []
        if not isinstance(items, list):
            raise ValueError("La consulta de códigos de barras devolvió una respuesta no válida.")
        for item in items:
            barcode = _normalize_barcode(item.get("barcode"))
            if barcode:
                result.add(barcode)
        if len(items) < page_size:
            break
        offset += page_size
    return result


def _load_products(supabase, branch_id: int) -> dict[str, int]:
    """Load every SKU for a branch using stable, bounded PostgREST pages."""
    page_size = 1000
    offset = 0
    result: dict[str, int] = {}
    while True:
        response = (
            supabase.table("products")
            .select("id, sku")
            .eq("supermarket_id", branch_id)
            .order("id")
            .range(offset, offset + page_size - 1)
            .execute()
        )
        items = response.data or []
        if not isinstance(items, list):
            raise ValueError("La consulta de productos devolvió una respuesta no válida.")
        for item in items:
            sku = str(item.get("sku") or "").strip()
            if sku:
                normalized_sku = sku.casefold()
                product_id = int(item["id"])
                existing_id = result.get(normalized_sku)
                if existing_id is not None and existing_id != product_id:
                    raise ValueError(
                        "El catálogo de esta sucursal contiene SKU ambiguos que solo "
                        "difieren en mayúsculas/minúsculas. Corrige esos productos "
                        "antes de importar ventas, inventario o precios."
                    )
                result[normalized_sku] = product_id
        if len(items) < page_size:
            break
        offset += page_size
    return result


def import_history_notice(row_count: int) -> str | None:
    """Disclose when the import history view reaches its recent-row cap."""
    if row_count > IMPORT_HISTORY_LIMIT:
        return (
            f"Se muestran las {IMPORT_HISTORY_LIMIT} importaciones más recientes. "
            "Los registros anteriores permanecen guardados."
        )
    return None


def _history(supabase, branch_id: int) -> list[dict]:
    query = (
        supabase.table("csv_imports")
        .select("id, file_name, import_type, status, rows_processed, rows_failed, error_details, coverage_start, coverage_end, uploaded_by, created_at")
        .eq("supermarket_id", branch_id)
        .order("created_at", desc=True)
        .order("id", desc=True)
        .limit(IMPORT_HISTORY_LIMIT + 1)
    )
    try:
        response = query.execute()
    except Exception as error:
        message = str(error).lower()
        missing_coverage_schema = (
            ("coverage_start" in message or "coverage_end" in message)
            and (
                "does not exist" in message
                or "42703" in message
                or "schema cache" in message
            )        )
        if not missing_coverage_schema:
            raise
        response = (
            supabase.table("csv_imports")
            .select("id, file_name, import_type, status, rows_processed, rows_failed, error_details, uploaded_by, created_at")
            .eq("supermarket_id", branch_id)
            .order("created_at", desc=True)
            .order("id", desc=True)
            .limit(IMPORT_HISTORY_LIMIT + 1)
            .execute()
        )
    data = response.data or []
    if not isinstance(data, list):
        raise ValueError("Respuesta de historial no válida.")
    for item in data:
        item.setdefault("coverage_start", None)
        item.setdefault("coverage_end", None)
    return data


def _recovery_eligible_imports(history: list[dict], principal: dict) -> list[dict]:
    """Only offer recovery for partial/failed imports created by this actor."""
    actor_id = str(principal.get("user_id") or "")
    if not actor_id:
        return []
    return [
        item for item in history
        if isinstance(item, dict)
        and str(item.get("uploaded_by") or "") == actor_id
        and str(item.get("status") or "").lower() in {"partial", "failed"}
        and item.get("import_type") in IMPORT_TYPES
        and item.get("id") is not None
    ]


def _supports_csv_recovery(supabase) -> bool:
    """Fail closed unless the durable recovery table and RPC contract exist."""
    try:
        supabase.table("csv_import_recovery_attempts").select("id").limit(1).execute()
    except Exception:
        return False

    probes = (
        ("pri_claim_csv_import_recovery", {
            "p_original_import_id": None,
            "p_supermarket_id": None,
            "p_recovery_file_name": None,
            "p_request_manifest": None,
        }),
        ("pri_match_csv_import_recovery_rows", {
            "p_recovery_import_id": None,
            "p_supermarket_id": None,
            "p_candidates": None,
        }),
        ("pri_finalize_csv_import_recovery", {
            "p_recovery_import_id": None,
            "p_supermarket_id": None,
            "p_expected_source_rows": None,
        }),
    )
    for rpc_name, arguments in probes:
        try:
            supabase.rpc(rpc_name, arguments).execute()
        except Exception as error:
            code = str(getattr(error, "code", "") or "")
            message = f"{code} {error}".lower()
            if not any(marker in message for marker in ("22023", "42501")):
                return False
        else:
            # A null-argument probe must fail validation; success would be unexpected.
            return False
    return True


def _render_recovery_controls(
    supabase,
    principal: dict,
    branch_id: int,
    history: list[dict],
) -> None:
    """Expose corrected-file recovery only to the original uploader with domain permissions."""
    eligible = _recovery_eligible_imports(history, principal)
    eligible = [
        item for item in eligible
        if has_permission(principal, "imports.create", branch_id=branch_id)
        and has_permission(
            principal,
            IMPORT_TYPES[item["import_type"]]["permission"],
            branch_id=branch_id,
        )
    ]
    if not eligible:
        return

    if not _supports_csv_recovery(supabase):
        st.info(
            "La conciliación de importaciones parciales aún no está disponible en esta base. "
            "PRI mantiene bloqueada la repetición automática hasta confirmar el esquema y los RPC."
        )
        return

    with st.expander("↻ Recuperar importaciones parciales o fallidas", expanded=False):
        st.caption(
            "Sube un CSV corregido para conciliar las filas ya guardadas y procesar únicamente "
            "las pendientes. PRI no repite filas confirmadas ni divide tickets POS."
        )
        for item in eligible:
            import_id = int(item["id"])
            import_type = str(item["import_type"])
            label = IMPORT_TYPES[import_type]["label"]
            with st.expander(
                f"{label} · Importación #{import_id} · {item.get('file_name') or 'CSV original'}",
                expanded=False,
            ):
                st.caption(
                    f"Estado original: {item.get('status')} · "
                    f"Guardadas: {int(item.get('rows_processed') or 0):,} · "
                    f"Con error: {int(item.get('rows_failed') or 0):,}"
                )
                uploaded = st.file_uploader(
                    "Archivo CSV corregido",
                    type=["csv"],
                    max_upload_size=10,
                    key=f"pri_recovery_file_{branch_id}_{import_id}",
                )
                if uploaded is None:
                    continue
                try:
                    frame = parse_csv_bytes(uploaded.getvalue())
                    valid, validation_errors = validate_dataframe(import_type, frame)
                except ValueError as error:
                    st.error(str(error))
                    continue

                st.caption(
                    f"Filas detectadas: {len(frame):,} · "
                    f"Válidas: {len(valid):,} · "
                    f"Con errores: {len(validation_errors):,}"
                )
                st.dataframe(frame.head(10), use_container_width=True, hide_index=True)
                if validation_errors:
                    st.warning("Las filas inválidas quedarán registradas como rechazadas.")
                    st.dataframe(
                        pd.DataFrame(validation_errors[:20]),
                        use_container_width=True,
                        hide_index=True,
                    )
                confirmed = st.checkbox(
                    f"Confirmo conciliar la importación #{import_id} en esta sucursal.",
                    key=f"pri_recovery_confirm_{branch_id}_{import_id}",
                )
                if st.button(
                    f"Conciliar importación #{import_id}",
                    key=f"pri_recovery_run_{branch_id}_{import_id}",
                    type="primary",
                    disabled=not confirmed or not (valid or validation_errors),
                ):
                    try:
                        result = recover_csv_import(
                            supabase,
                            principal,
                            branch_id,
                            import_id,
                            uploaded.name,
                            valid,
                            validation_errors,
                        )
                        status = result.get("status")
                        if status == "completed":
                            st.success(
                                f"Recuperación #{result['import_id']} completada: "
                                f"{result['processed']:,} filas confirmadas; "
                                f"{result.get('matched', 0):,} ya estaban guardadas."
                            )
                        elif status == "partial":
                            st.warning(
                                f"Recuperación #{result['import_id']} parcial: "
                                f"{result['processed']:,} filas confirmadas y "
                                f"{result['failed']:,} rechazadas."
                            )
                        elif status == "failed":
                            st.error(
                                f"Recuperación #{result['import_id']} finalizó sin filas confirmadas."
                            )
                        else:
                            st.warning(
                                f"Recuperación #{result['import_id']} sigue en conciliación. "
                                "PRI no volverá a escribir filas confirmadas; revisa el historial "
                                "antes de iniciar otro intento."
                            )
                        st.rerun()
                    except Exception:
                        st.error(
                            "No se pudo completar la conciliación. PRI conservó el estado durable "
                            "y bloqueó cualquier repetición no confirmada."
                        )


def _supports_import_provenance(supabase, import_type: str) -> bool:
    """Fail closed unless the ledger and all required RPCs are reachable."""
    rpc_contracts = {
        "products": ("pri_import_product_catalog_row", {
            "p_import_id": None, "p_supermarket_id": None,
            "p_source_row_number": None, "p_name": None,
            "p_sku": None, "p_barcode": None, "p_brand": None,
            "p_category": None, "p_unit": None, "p_price": None,
            "p_stock_quantity": None, "p_minimum_stock": None,
        }),
        "daily_sales": ("pri_import_daily_sales_observation", {
            "p_import_id": None, "p_supermarket_id": None,
            "p_product_id": None, "p_sale_date": None,
            "p_quantity_sold": None, "p_total_amount": None,
            "p_source_row_number": None,
        }),
        "inventory": ("pri_import_inventory_snapshot", {
            "p_import_id": None, "p_supermarket_id": None,
            "p_product_id": None, "p_stock_quantity": None,
            "p_minimum_stock": None, "p_source_row_number": None,
        }),
        "prices": ("pri_import_price_with_provenance", {
            "p_import_id": None, "p_supermarket_id": None,
            "p_product_id": None, "p_price": None,
            "p_source": None, "p_source_row_number": None,
        }),
        "individual_sales": ("pri_import_sale_with_provenance", {
            "p_import_id": None, "p_supermarket_id": None,
            "p_external_id": None, "p_sold_at": None,
            "p_source": None, "p_items": None,
        }),
    }
    contract = rpc_contracts.get(import_type)
    if contract is None:
        return False

    try:
        supabase.table("csv_import_rows").select("id").limit(1).execute()
        if import_type == "daily_sales":
            supabase.table("daily_sales_import_observations").select("id").limit(1).execute()
            supabase.table("csv_imports").select("coverage_start, coverage_end").limit(1).execute()
    except Exception:
        return False

    def validates_null_call(name: str, arguments: dict) -> bool:
        try:
            supabase.rpc(name, arguments).execute()
        except Exception as error:
            return str(getattr(error, "code", "")) == "22023" or "22023" in str(error)
        return False

    rpc_name, arguments = contract
    if not validates_null_call(rpc_name, arguments):
        return False
    if import_type == "inventory":
        return validates_null_call("pri_capture_csv_inventory_baseline", {
            "p_import_id": None,
            "p_supermarket_id": None,
            "p_product_ids": None,
        })
    return True

def _supports_file_hash(supabase) -> bool:
    """Detect whether the csv_imports fingerprint migration is available."""
    try:
        supabase.table("csv_imports").select("file_hash").limit(1).execute()
        return True
    except Exception as error:
        message = str(error).lower()
        missing_column = (
            "file_hash" in message
            and (
                "does not exist" in message
                or "42703" in message
                or "schema cache" in message
            )
        )
        if missing_column:
            return False
        raise RuntimeError("No se pudo verificar la protección contra archivos repetidos.") from error


def _find_import_by_hash(
    supabase,
    branch_id: int,
    import_type: str,
    file_hash: str,
) -> dict | None:
    """Find a prior import with the same branch, type, and exact file bytes."""
    response = (
        supabase.table("csv_imports")
        .select("id, status, rows_processed, rows_failed, created_at")
        .eq("supermarket_id", branch_id)
        .eq("import_type", import_type)
        .eq("file_hash", file_hash)
        .limit(1)
        .execute()
    )
    data = response.data or []
    if not isinstance(data, list):
        raise ValueError("Respuesta de idempotencia no válida.")
    return data[0] if data else None


def _duplicate_import_result(existing: dict) -> dict:
    """Classify an identical prior upload without replaying uncertain business writes.

    Only a completed import is a terminal duplicate. Partial/failed imports need
    row-level reconciliation before retry, while processing/unknown states need
    operator intervention because committed rows cannot be inferred safely.
    """
    previous_status = str(existing.get("status") or "").strip().lower()
    if previous_status == "completed":
        status = "duplicate"
    elif previous_status in {"partial", "failed"}:
        status = "recovery_required"
    else:
        status = "manual_intervention"

    return {
        "import_id": int(existing["id"]),
        "processed": int(existing.get("rows_processed") or 0),
        "failed": int(existing.get("rows_failed") or 0),
        "status": status,
        "errors": [],
        "idempotency_enabled": True,
        "previous_status": previous_status or None,
        "created_at": existing.get("created_at"),
        "writes_skipped": True,
    }

def _record_import_row_outcomes(
    supabase, import_id: int, branch_id: int,
    validation_errors: list[dict], write_errors: list[dict],
) -> int:
    """Persist sanitized rejected/unknown outcomes without storing raw error text."""
    outcomes: dict[int, dict[str, Any]] = {}

    def add_rows(item: dict, status: str, error_code: str) -> None:
        source_rows = item.get("source_rows")
        if not isinstance(source_rows, list):
            source_rows = [item.get("row")]
        for value in source_rows:
            if isinstance(value, bool) or not isinstance(value, int) or not 2 <= value <= MAX_ROWS + 1:
                continue
            candidate = {
                "source_row_number": value,
                "status": status,
                "error_code": error_code,
            }
            previous = outcomes.get(value)
            if previous is None or status == "unknown":
                outcomes[value] = candidate

    for item in validation_errors:
        if isinstance(item, dict):
            add_rows(item, "rejected", "VALIDATION_ERROR")
    for item in write_errors:
        if not isinstance(item, dict):
            continue
        if item.get("outcome_unknown"):
            add_rows(item, "unknown", "UNKNOWN_RPC_OUTCOME")
        else:
            add_rows(item, "rejected", "WRITE_REJECTED")

    if not outcomes:
        return 0

    payload = [outcomes[number] for number in sorted(outcomes)]
    response = supabase.rpc("pri_record_import_row_outcomes", {
        "p_import_id": int(import_id),
        "p_supermarket_id": int(branch_id),        "p_outcomes": payload,
    }).execute()
    data = getattr(response, "data", None)
    if isinstance(data, list) and data:
        data = data[0]
    if not isinstance(data, dict) or data.get("accepted") is not True:
        raise RuntimeError("No se pudo confirmar el registro durable de resultados.")
    recorded = data.get("recorded")
    preserved = data.get("preserved_terminal")
    if not isinstance(recorded, int) or not isinstance(preserved, int):
        raise RuntimeError("Respuesta no válida al registrar resultados de importación.")
    if recorded + preserved != len(payload):
        raise RuntimeError("El ledger no confirmó todos los resultados de importación.")
    return len(payload)


def _reconcile_import_ledger(
    supabase, import_id: int, branch_id: int, import_type: str,
    expected_source_rows: list[int],
) -> dict[str, int]:
    """Derive final import counters from durable row provenance, never memory.

    A missing, pending, processing, malformed, or mismatched ledger row remains
    unresolved. It is not counted as committed or rejected and keeps the parent
    import in processing so a retry cannot mistake uncertainty for rollback.
    """
    expected = {int(number) for number in expected_source_rows}
    target_tables = {
        "products": "products",
        "daily_sales": "daily_sales",
        "inventory": "inventory",
        "prices": "price_history",
        "individual_sales": "sales",
    }
    expected_target = target_tables.get(import_type)
    if expected_target is None:
        raise ValueError("Tipo de importación sin destino de ledger reconocido.")

    rows: list[dict] = []
    page_size = 1000
    offset = 0
    while True:
        response = (
            supabase.table("csv_import_rows")
            .select("source_row_number,status,target_table,target_record_id")
            .eq("import_id", int(import_id))
            .eq("supermarket_id", int(branch_id))
            .order("source_row_number")
            .range(offset, offset + page_size - 1)
            .execute()
        )
        page = getattr(response, "data", None)
        if not isinstance(page, list):
            raise RuntimeError("No se pudo reconciliar el ledger de importación.")
        rows.extend(page)
        if len(page) < page_size:
            break
        offset += page_size

    by_number: dict[int, dict] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise RuntimeError("El ledger devolvió una fila no válida.")
        number = row.get("source_row_number")
        if isinstance(number, bool) or not isinstance(number, int) or number in by_number:
            raise RuntimeError("El ledger contiene números de fila duplicados o inválidos.")
        by_number[number] = row

    committed = rejected = unknown = unresolved = 0
    for number in expected:
        row = by_number.get(number)
        if row is None:
            unresolved += 1
            continue
        status = row.get("status")
        if status == "committed":
            target_id = row.get("target_record_id")
            if (
                row.get("target_table") == expected_target
                and isinstance(target_id, int)
                and not isinstance(target_id, bool)
                and target_id > 0
            ):
                committed += 1
            else:
                unresolved += 1
        elif status == "rejected":
            rejected += 1
        elif status == "unknown":
            unknown += 1
        else:
            unresolved += 1

    # Unexpected provenance must not silently disappear from the reconciliation.
    unresolved += len(set(by_number) - expected)
    return {
        "committed": committed,
        "rejected": rejected,
        "unknown": unknown,
        "unresolved": unresolved,
    }


def _expected_import_source_rows(valid: list[dict], errors: list[dict]) -> list[int]:
    """Collect every CSV source row represented by validation or write inputs."""
    numbers: set[int] = set()
    for record in valid:
        value = record.get("row_number") if isinstance(record, dict) else None
        if isinstance(value, int) and not isinstance(value, bool) and 2 <= value <= MAX_ROWS + 1:
            numbers.add(value)
    for item in errors:
        if not isinstance(item, dict):
            continue
        values = item.get("source_rows")
        if not isinstance(values, list):
            values = [item.get("row")]
        for value in values:
            if isinstance(value, int) and not isinstance(value, bool) and 2 <= value <= MAX_ROWS + 1:
                numbers.add(value)
    return sorted(numbers)


def _failed_row_count(errors: list[dict]) -> int:
    """Count rejected CSV rows, including every line of a rejected ticket."""
    return sum(
        max(1, int(item.get("rows_failed") or 1))
        for item in errors
        if isinstance(item, dict)
    )


def _import_status(processed: int, failed: int) -> str:
    """Classify a finished import without treating mixed results as full success."""
    if processed > 0 and failed > 0:
        return "partial"
    if processed > 0:
        return "completed"
    if failed > 0:
        return "failed"
    return "completed"



def _recovery_json_number(value: Decimal) -> int | float:
    """Encode a validated Decimal as a JSON number without string coercion."""
    if not value.is_finite():
        raise ValueError("El candidato de recuperación contiene un número no finito.")
    if value == value.to_integral_value():
        return int(value)
    return float(value)


def _build_recovery_candidates(
    import_type: str,
    records: list[dict],
    product_by_sku: dict[str, int],
) -> list[dict]:
    """Build exact destination-shaped payloads used by the database HMAC."""
    if import_type not in {"products", "daily_sales", "prices", "inventory", "individual_sales"}:
        raise ValueError("Tipo de importación no compatible con recuperación.")

    candidates: list[dict] = []
    if import_type == "individual_sales":
        grouped: dict[str, list[dict]] = {}
        for record in records:
            values = record["values"]
            grouped.setdefault(values["external_id"], []).append(record)

        for external_id, ticket_rows in grouped.items():
            sold_at_values = {row["values"]["sold_at"] for row in ticket_rows}
            if len(sold_at_values) != 1:
                # The ordinary writer records the entire ticket as rejected.
                continue
            items = []
            missing_product = False
            for record in ticket_rows:
                values = record["values"]
                product_id = product_by_sku.get(values["sku"].casefold())
                if product_id is None:
                    missing_product = True
                    break
                # Match the atomic POS RPC destination scales exactly:
                # quantity numeric(14,3), unit_price/discount numeric(14,2).
                quantity = Decimal(values["quantity"]).quantize(
                    Decimal("0.001"), rounding=ROUND_HALF_UP
                )
                unit_price = Decimal(values["unit_price"]).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                discount = Decimal(values.get("discount") or "0").quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                items.append({
                    "product_id": int(product_id),
                    "quantity": _recovery_json_number(quantity),
                    "unit_price": _recovery_json_number(unit_price),
                    "discount": _recovery_json_number(discount),
                })
            if missing_product:
                # The writer will reject the indivisible ticket; never hash a partial ticket.
                continue
            sold_at = datetime.fromisoformat(
                next(iter(sold_at_values)).replace("Z", "+00:00")
            )
            if sold_at.tzinfo is None:
                raise ValueError("La fecha del ticket no tiene zona horaria.")
            sold_at_utc = sold_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")
            items.sort(key=lambda item: (
                item["product_id"],
                Decimal(str(item["quantity"])),
                Decimal(str(item["unit_price"])),
                Decimal(str(item["discount"])),
            ))
            total = sum(
                Decimal(str(item["quantity"])) * Decimal(str(item["unit_price"]))
                - Decimal(str(item["discount"]))
                for item in items
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            candidates.append({
                "source_row_numbers": [int(row["row_number"]) for row in ticket_rows],
                "payload": {
                    "external_id": external_id,
                    "sold_at_utc": sold_at_utc,
                    "total_amount": _recovery_json_number(total),
                    "items": items,
                },
            })
    else:
        for record in records:
            values = record["values"]
            row_number = int(record["row_number"])
            if import_type == "products":
                payload = {
                    "name": values["name"],
                    "sku": values.get("sku"),
                    "barcode": values.get("barcode"),
                    "brand": values.get("brand"),
                    "category": values.get("category"),
                    "unit": values.get("unit"),
                }
            else:
                product_id = product_by_sku.get(values["sku"].casefold())
                if product_id is None:
                    # The regular writer will persist a rejected outcome for this row.
                    continue
                if import_type == "inventory":
                    payload = {
                        "product_id": int(product_id),
                        "stock_quantity": _recovery_json_number(
                            Decimal(values["stock_quantity"]).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
                        ),
                        "minimum_stock": _recovery_json_number(
                            Decimal(values.get("minimum_stock") or "0").quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
                        ),
                    }
                elif import_type == "daily_sales":
                    payload = {
                        "product_id": int(product_id),
                        "sale_date": values["sale_date"],
                        # Match numeric(14,3) and numeric(14,2) destination storage.
                        "quantity_sold": _recovery_json_number(
                            Decimal(values["quantity_sold"]).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
                        ),
                        "total_amount": _recovery_json_number(
                            Decimal(values["total_amount"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                        ),
                    }
                else:
                    payload = {
                        "product_id": int(product_id),
                        # price_history.price is numeric(14,2).
                        "price": _recovery_json_number(
                            Decimal(values["price"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                        ),
                        "source": values.get("source") or "csv",
                    }
            candidates.append({
                "source_row_numbers": [row_number],
                "payload": payload,
            })

    candidates.sort(key=lambda candidate: min(candidate["source_row_numbers"]))
    return candidates


def _recovery_rpc_data(response) -> dict:
    """Normalize PostgREST scalar/table RPC response shapes."""
    data = getattr(response, "data", None)
    if isinstance(data, list) and data:
        data = data[0]
    if not isinstance(data, dict):
        raise RuntimeError("PRI devolvió una respuesta de recuperación no válida.")
    return data



def _recovery_request_manifest(
    original_import_id: int,
    branch_id: int,
    import_type: str,
    expected_rows: list[int],
    candidates: list[dict],
    validation_errors: list[dict],
) -> dict:
    """Build the canonical request manifest persisted and hashed by PostgreSQL."""
    return {
        "original_import_id": int(original_import_id),
        "branch_id": int(branch_id),
        "import_type": str(import_type),
        "expected_rows": sorted(int(number) for number in expected_rows),
        "candidates": candidates,
        "validation_errors": validation_errors,
    }

def recover_csv_import(
    supabase,
    principal: dict,
    branch_id: int,
    original_import_id: int,
    recovery_file_name: str,
    valid: list[dict],
    validation_errors: list[dict],
) -> dict:
    """Safely reconcile a corrected CSV against an earlier partial/failed import.

    This orchestration is intentionally not exposed in the Streamlit UI yet.
    It claims a child import, matches committed rows server-side, replays only
    unmatched valid rows through the existing atomic writers, records rejects,
    and lets PostgreSQL derive the terminal state from the complete child ledger.
    """
    original_import_id = int(original_import_id)
    branch_id = int(branch_id)
    metadata_response = (
        supabase.table("csv_imports")
        .select("id,import_type,coverage_start,coverage_end")
        .eq("id", original_import_id)
        .eq("supermarket_id", branch_id)
        .single()
        .execute()
    )
    original = getattr(metadata_response, "data", None)
    if not isinstance(original, dict):
        raise RuntimeError("No se pudo verificar la importación original.")
    import_type = original.get("import_type")
    if import_type not in {"products", "daily_sales", "prices", "inventory", "individual_sales"}:
        raise ValueError("La importación original no admite recuperación.")
    if import_type == "daily_sales":
        start = original.get("coverage_start")
        end = original.get("coverage_end")
        if not start or not end:
            raise ValueError("La importación original no tiene un período verificable.")
        outside = [
            row["row_number"] for row in valid
            if not start <= row["values"]["sale_date"] <= end
        ]
        if outside:
            raise ValueError("El archivo corregido contiene fechas fuera del período original.")

    expected_rows = _expected_import_source_rows(valid, validation_errors)
    if not expected_rows:
        raise ValueError("El archivo corregido no contiene filas válidas ni errores que conciliar.")

    # Complete all local/database read-only preflight before creating a durable
    # active attempt; a catalog lookup failure must not strand a claimed child.
    product_by_sku = _load_products(supabase, branch_id)
    candidates = _build_recovery_candidates(import_type, valid, product_by_sku)
    if import_type == "inventory":
        candidate_products = [
            candidate["payload"]["product_id"] for candidate in candidates
        ]
        if len(candidate_products) != len(set(candidate_products)):
            raise ValueError(
                "El archivo de inventario corregido contiene más de una fila para el mismo producto."
            )
    candidate_rows = {
        int(number)
        for candidate in candidates
        for number in candidate["source_row_numbers"]
    }

    request_manifest = _recovery_request_manifest(
        original_import_id, branch_id, import_type,
        expected_rows, candidates, validation_errors,
    )
    claim = _recovery_rpc_data(supabase.rpc("pri_claim_csv_import_recovery", {
        "p_original_import_id": original_import_id,
        "p_supermarket_id": branch_id,
        "p_recovery_file_name": recovery_file_name[:255],
        "p_request_manifest": request_manifest,
    }).execute())
    if (
        claim.get("accepted") is not True
        or not isinstance(claim.get("recovery_import_id"), int)
        or claim.get("status") not in {
            "claimed", "processing", "unknown", "completed", "partial", "failed", "cancelled"
        }
    ):
        raise RuntimeError("PRI no pudo reclamar el intento de recuperación.")
    recovery_import_id = int(claim["recovery_import_id"])

    # A lost claim response can be retried safely: the same durable child ID
    # is returned and every row writer reconciles its immutable source-row
    # outcome before making a write. Terminal retries never re-enter writers.
    if claim.get("idempotent") is True and claim["status"] in {
        "completed", "partial", "failed", "cancelled"
    }:
        return {
            "import_id": recovery_import_id,
            "original_import_id": original_import_id,
            "processed": int(claim.get("committed") or 0),
            "failed": int(claim.get("rejected") or 0),
            "status": claim["status"],
            "matched": 0,
            "replayed": 0,
            "errors": [],
            "idempotency_enabled": True,
            "writes_skipped": True,
        }
    if claim.get("status") == "unknown":
        return {
            "import_id": recovery_import_id,
            "original_import_id": original_import_id,
            "processed": int(claim.get("committed") or 0),
            "failed": int(claim.get("rejected") or 0),
            "status": "processing",
            "matched": 0,
            "replayed": 0,
            "errors": [],
            "idempotency_enabled": True,
            "writes_skipped": True,
            "reconciliation_required": True,
        }
    if claim.get("status") not in {"processing", "claimed"} or claim.get("idempotent") not in {True, False}:
        raise RuntimeError("PRI no pudo reservar o reanudar el intento de recuperación.")
    match = _recovery_rpc_data(supabase.rpc("pri_match_csv_import_recovery_rows", {
        "p_recovery_import_id": recovery_import_id,
        "p_supermarket_id": branch_id,
        "p_candidates": candidates,
    }).execute())
    if match.get("accepted") is not True:
        raise RuntimeError("PRI no pudo cotejar las filas de la importación original.")

    matched_values = match.get("matched_rows")
    replay_values = match.get("replay_rows")
    if not isinstance(matched_values, list) or not isinstance(replay_values, list):
        raise RuntimeError("El cotejo no devolvió los conjuntos de filas coincidentes y pendientes.")
    matched_rows = set()
    for number in matched_values:
        if isinstance(number, bool) or not isinstance(number, int) or number < 2 or number > MAX_ROWS + 1:
            raise RuntimeError("El cotejo devolvió un número de fila inválido.")
        if number in matched_rows:
            raise RuntimeError("El cotejo devolvió filas coincidentes duplicadas.")
        matched_rows.add(number)
    replay_candidate_rows = set()
    for number in replay_values:
        if isinstance(number, bool) or not isinstance(number, int) or number < 2 or number > MAX_ROWS + 1:
            raise RuntimeError("El cotejo devolvió una fila pendiente inválida.")
        if number in replay_candidate_rows:
            raise RuntimeError("El cotejo devolvió filas pendientes duplicadas.")
        replay_candidate_rows.add(number)
    if matched_rows & replay_candidate_rows or matched_rows | replay_candidate_rows != candidate_rows:
        raise RuntimeError("El cotejo no cubrió de forma consistente todas las filas candidatas.")

    valid_rows = {
        int(record["row_number"]) for record in valid
        if isinstance(record, dict) and isinstance(record.get("row_number"), int)
    }
    if not matched_rows.issubset(valid_rows):
        raise RuntimeError("El cotejo incluyó filas que no pertenecen al archivo corregido.")

    # A POS ticket is indivisible: either every line was matched or none was.
    if import_type == "individual_sales":
        tickets: dict[str, set[int]] = {}
        for record in valid:
            tickets.setdefault(record["values"]["external_id"], set()).add(int(record["row_number"]))
        if any(rows & matched_rows and not rows.issubset(matched_rows) for rows in tickets.values()):
            raise RuntimeError("El cotejo intentó separar las líneas de un ticket POS.")

    replay_records = [
        record for record in valid if int(record["row_number"]) not in matched_rows
    ]
    processed, write_errors = _write_records(
        supabase, import_type, branch_id, replay_records, product_by_sku,
        import_id=recovery_import_id,
    )

    _record_import_row_outcomes(
        supabase, recovery_import_id, branch_id,
        validation_errors, write_errors,
    )
    finalized = _recovery_rpc_data(supabase.rpc("pri_finalize_csv_import_recovery", {
        "p_recovery_import_id": recovery_import_id,
        "p_supermarket_id": branch_id,
        "p_expected_source_rows": expected_rows,
    }).execute())
    if finalized.get("accepted") is not True or finalized.get("status") not in {
        "processing", "completed", "partial", "failed"
    }:
        raise RuntimeError("PRI no pudo finalizar la conciliación de la recuperación.")

    return {
        "import_id": recovery_import_id,
        "original_import_id": original_import_id,
        "processed": int(finalized.get("committed") or 0),
        "failed": int(finalized.get("rejected") or 0),
        "status": finalized["status"],
        "matched": len(matched_rows),
        "replayed": max(0, len(valid_rows) - len(matched_rows)),
        "errors": (validation_errors + write_errors)[:100],
        "idempotency_enabled": True,
        "writes_skipped": finalized["status"] == "processing",
    }



def _capture_inventory_import_baseline(
    supabase, import_id: int, branch_id: int, product_ids: list[int],
) -> None:
    """Persist the inventory state baseline before any snapshot writer runs."""
    normalized_ids = sorted({int(product_id) for product_id in product_ids})
    if not normalized_ids:
        return
    response = supabase.rpc("pri_capture_csv_inventory_baseline", {
        "p_import_id": int(import_id),
        "p_supermarket_id": int(branch_id),
        "p_product_ids": normalized_ids,
    }).execute()
    data = getattr(response, "data", None)
    if isinstance(data, list) and data:
        data = data[0]
    if not isinstance(data, dict) or data.get("accepted") is not True:
        raise RuntimeError("PRI no pudo confirmar el baseline del inventario.")


def _execute_import(
    supabase, principal: dict, branch_id: int,
    file_name: str, import_type: str, valid: list[dict],
    validation_errors: list[dict], file_hash: str | None = None,
    coverage_start: date | str | None = None,
    coverage_end: date | str | None = None,
) -> dict:
    """Create import audit record, process data, and persist its outcome."""
    if import_type == "daily_sales":
        if coverage_start is None or coverage_end is None:
            raise ValueError("Debes declarar el período completo cubierto por el archivo.")
        coverage_start = (
            date.fromisoformat(coverage_start) if isinstance(coverage_start, str)
            else coverage_start
        )
        coverage_end = (
            date.fromisoformat(coverage_end) if isinstance(coverage_end, str)
            else coverage_end
        )
        if not isinstance(coverage_start, date) or not isinstance(coverage_end, date):
            raise ValueError("El período declarado no es válido.")
        if coverage_end < coverage_start or (coverage_end - coverage_start).days > 365:
            raise ValueError("El período debe ser válido y no superar 366 días.")
        outside = [
            row["row_number"] for row in valid
            if not coverage_start <= date.fromisoformat(row["values"]["sale_date"]) <= coverage_end
        ]
        if outside:
            raise ValueError(
                "Hay filas fuera del período declarado (filas CSV: "
                + ", ".join(str(number) for number in outside[:10]) + ")."
            )
    hash_supported = _supports_file_hash(supabase) if file_hash else False
    if file_hash and hash_supported:
        existing = _find_import_by_hash(supabase, branch_id, import_type, file_hash)
        if existing:
            return _duplicate_import_result(existing)

    log_payload = {
        "supermarket_id": branch_id,
        "uploaded_by": principal.get("user_id"),
        "file_name": file_name[:255],
        "import_type": import_type,
        "status": "processing",
        "rows_processed": 0,
        "rows_failed": len(validation_errors),
        "error_details": validation_errors[:100],
    }
    if import_type == "daily_sales":
        log_payload["coverage_start"] = coverage_start.isoformat()
        log_payload["coverage_end"] = coverage_end.isoformat()
    if file_hash and hash_supported:
        log_payload["file_hash"] = file_hash
    try:
        import_log = (
            supabase.table("csv_imports")
            .insert(log_payload)
            .select("id")
            .single()
            .execute()
        )
    except Exception as error:
        # The unique partial index is the concurrency guard for simultaneous uploads.
        if file_hash and hash_supported:
            try:
                existing = _find_import_by_hash(supabase, branch_id, import_type, file_hash)
            except Exception:
                existing = None
            if existing:
                return _duplicate_import_result(existing)
        raise RuntimeError("No se pudo registrar la importación.") from error
    log_data = getattr(import_log, "data", None) or {}
    import_id = log_data.get("id")
    if import_id is None:
        raise RuntimeError("No se pudo crear el registro de importación.")

    processed = 0
    write_errors: list[dict] = []
    try:
        # Resolve the branch catalog for every import type. Besides mapping SKUs
        # to product IDs, this detects case-insensitive collisions before they can
        # make a later sales/inventory import resolve to an arbitrary product.
        product_by_sku = _load_products(supabase, branch_id)

        if import_type == "products":
            existing_barcodes = _load_product_barcodes(supabase, branch_id)
            accepted_records = []
            for record in valid:
                barcode = _normalize_barcode(record["values"].get("barcode"))
                if barcode and barcode in existing_barcodes:
                    validation_errors.append({
                        "row": record["row_number"],
                        "error": "El código de barras ya pertenece a otro producto de esta sucursal.",
                    })
                else:
                    accepted_records.append(record)
            valid = accepted_records

        if import_type == "inventory":
            product_ids = [
                int(product_by_sku[record["values"]["sku"].casefold()])
                for record in valid
                if record["values"]["sku"].casefold() in product_by_sku
            ]
            _capture_inventory_import_baseline(
                supabase, int(import_id), int(branch_id), product_ids
            )

        processed, write_errors = _write_records(
            supabase, import_type, branch_id, valid, product_by_sku,
            import_id=int(import_id),
        )
        all_errors = (validation_errors + write_errors)[:100]
        try:
            _record_import_row_outcomes(
                supabase, int(import_id), branch_id,
                validation_errors, write_errors,
            )
        except Exception:
            raise
        reconciliation = _reconcile_import_ledger(
            supabase, int(import_id), branch_id, import_type,
            _expected_import_source_rows(valid, validation_errors),
        )
        # The ledger is authoritative: RPC response loss and Python counters
        # cannot turn an unconfirmed row into a committed or rejected result.
        processed = reconciliation["committed"]
        failed = reconciliation["rejected"]
        unresolved = reconciliation["unknown"] > 0 or reconciliation["unresolved"] > 0
        status = "processing" if unresolved else _import_status(processed, failed)
        (
            supabase.table("csv_imports")
            .update({
                "status": status,
                "rows_processed": processed,
                "rows_failed": failed,
                "error_details": all_errors or None,
            })
            .eq("id", int(import_id))
            .eq("supermarket_id", branch_id)
            .execute()
        )
    except Exception as error:
        # Never intentionally leave an import marked as processing after a
        # downstream failure. The update is best-effort if the database itself
        # is unavailable; the original failure is still surfaced to the UI.
        # Persist known validation/write failures when possible. Repeating this
        # call is safe: the database preserves terminal ledger outcomes.
        try:
            _record_import_row_outcomes(                supabase, int(import_id), branch_id,
                validation_errors, write_errors,
            )
        except Exception:
            pass
        failure_details = (
            validation_errors
            + write_errors
            + [{
                "row": 0,
                "error": "La importación se interrumpió por un error interno. "
                         "Revisa la conexión, los permisos y vuelve a intentarlo.",
            }]
        )[:100]
        # Re-read committed/rejected/unknown outcomes after any exception. A
        # timeout can happen after PostgreSQL committed, so in-memory counters        # and the exception itself are not evidence of rollback.
        processed = 0
        recovery_failed = 0
        try:
            reconciliation = _reconcile_import_ledger(
                supabase, int(import_id), branch_id, import_type,
                _expected_import_source_rows(valid, validation_errors),
            )
            processed = reconciliation["committed"]
            recovery_failed = reconciliation["rejected"]
            unresolved = (
                reconciliation["unknown"] > 0
                or reconciliation["unresolved"] > 0
            )
            recovery_status = (
                "processing" if unresolved
                else _import_status(processed, recovery_failed)
            )
            if (
                not _expected_import_source_rows(valid, validation_errors)
                and processed == 0 and recovery_failed == 0
                and not unresolved
            ):
                # The orchestration failed before any source rows existed; keep
                # the operational failure visible instead of reporting success.
                recovery_failed = 1
                recovery_status = "failed"
        except Exception:
            # If the ledger cannot be read, preserve uncertainty explicitly.
            recovery_failed = 0
            recovery_status = "processing"
        try:
            (
                supabase.table("csv_imports")
                .update({
                    "status": recovery_status,
                    "rows_processed": processed,
                    "rows_failed": recovery_failed,
                    "error_details": failure_details,
                })
                .eq("id", int(import_id))
                .eq("supermarket_id", branch_id)
                .execute()
            )
        except Exception:
            pass
        raise RuntimeError("No se pudo completar la importación.") from error

    return {
        "import_id": int(import_id),
        "processed": processed,
        "failed": failed,
        "status": status,
        "errors": all_errors,
        "idempotency_enabled": hash_supported,
    }


def _has_valid_coverage_selection(provenance_ready: bool, coverage_range: Any) -> bool:
    """Return whether a daily-sales coverage range is available and well-formed."""
    return (
        provenance_ready
        and isinstance(coverage_range, (tuple, list))
        and len(coverage_range) == 2
        and all(isinstance(value, date) for value in coverage_range)
    )


def render_imports_page(supabase, principal: dict,
                        selected_branches: list[dict[str, Any]]) -> None:
    """Render CSV upload, permission-aware processing and import history."""
    st.subheader("Importación de datos CSV")
    readable = [
        branch for branch in selected_branches
        if isinstance(branch, dict)
        and branch.get("id") is not None
        and has_permission(principal, "imports.read", branch_id=int(branch["id"]))
    ]
    if not readable:
        st.info("Tu rol no tiene permiso para consultar importaciones en este alcance.")
        return

    from src.integration_center import render_integrated_data_center
    render_integrated_data_center(supabase, principal, readable)
    st.divider()

    branch_by_label = {
        f"{branch.get('name') or 'Sucursal'} · #{branch['id']}": branch
        for branch in readable
    }
    if len(readable) > 1:
        selected_label = st.selectbox(
            "Sucursal de importación",
            list(branch_by_label),
            key="pri_import_branch",
        )
        branch = branch_by_label[selected_label]
    else:
        branch = readable[0]
        st.caption(f"Sucursal: {branch.get('name') or 'Sucursal'} · #{branch['id']}")
    branch_id = int(branch["id"])

    can_log = has_permission(principal, "imports.create", branch_id=branch_id)
    allowed_types = [
        key for key, spec in IMPORT_TYPES.items()
        if can_log and has_permission(
            principal, spec["permission"], branch_id=branch_id
        )
    ]

    if allowed_types:
        with st.expander("＋ Nueva importación", expanded=True):
            selected_type = st.selectbox(
                "Tipo de información",
                allowed_types,
                format_func=lambda key: IMPORT_TYPES[key]["label"],
                key=f"pri_import_type_{branch_id}",
            )
            st.caption(IMPORT_TYPES[selected_type]["description"])
            uploaded = st.file_uploader(
                "Archivo CSV, Excel o PDF con texto seleccionable",
                type=["csv", "xlsx", "xls", "pdf"],
                max_upload_size=10,
                key=f"pri_import_file_{branch_id}_{selected_type}",
            )
            if uploaded is not None:
                try:
                    provenance_ready = _supports_import_provenance(supabase, selected_type)
                    if not provenance_ready:
                        st.warning(
                            "Importación bloqueada: PRI no pudo confirmar que el ledger de filas "
                            "y el RPC atómico estén disponibles para este tipo de archivo. "
                            "Verifica las migraciones de procedencia y la caché de API de Supabase. "
                            "No se procesará ninguna fila."
                        )
                    frame = _parse_import_upload(uploaded)
                    valid, validation_errors = validate_dataframe(selected_type, frame)
                    catalog_permissions_ready = True
                    if selected_type == "products":
                        needs_price = any(row["values"].get("price") is not None for row in valid)
                        needs_inventory = any(row["values"].get("stock_quantity") is not None for row in valid)
                        if needs_price and not has_permission(principal, "prices.create", branch_id=branch_id):
                            catalog_permissions_ready = False
                            st.error("El archivo incluye precios, pero tu rol no tiene permiso para registrar precios. No se guardará ninguna fila.")
                        if needs_inventory and not has_permission(principal, "inventory.update", branch_id=branch_id):
                            catalog_permissions_ready = False
                            st.error("El archivo incluye existencias, pero tu rol no tiene permiso para actualizar inventario. No se guardará ninguna fila.")
                    coverage_start = None
                    coverage_end = None
                    coverage_valid = provenance_ready
                    if selected_type == "daily_sales":
                        coverage_range = st.date_input(
                            "Período completo que cubre el archivo (incluye días sin ventas)",
                            value=(date.today(), date.today()),
                            key=f"pri_daily_sales_coverage_{branch_id}",
                        )
                        if _has_valid_coverage_selection(provenance_ready, coverage_range):
                            coverage_start, coverage_end = coverage_range
                            if coverage_end < coverage_start or (coverage_end - coverage_start).days > 365:
                                coverage_valid = False
                                st.error("El período debe ser válido y no superar 366 días.")
                            else:
                                outside_rows = [
                                    row["row_number"] for row in valid
                                    if not coverage_start <= date.fromisoformat(row["values"]["sale_date"]) <= coverage_end
                                ]
                                if outside_rows:
                                    coverage_valid = False
                                    st.error(
                                        "Hay ventas fuera del período declarado. Filas CSV: "
                                        + ", ".join(str(number) for number in outside_rows[:10])
                                    )
                        elif provenance_ready:
                            coverage_valid = False
                            st.info("Selecciona la fecha inicial y final del período.")
                    st.caption(
                        f"Filas detectadas: {len(frame):,} · "
                        f"Válidas: {len(valid):,} · "
                        f"Con errores: {len(validation_errors):,}"
                    )
                    st.dataframe(frame.head(10), use_container_width=True, hide_index=True)
                    if validation_errors:
                        st.warning("Algunas filas no cumplen el formato. Se omitirán.")
                        st.dataframe(
                            pd.DataFrame(validation_errors[:20]),
                            use_container_width=True,
                            hide_index=True,
                        )
                    confirmed = st.checkbox(
                        "Confirmo importar las filas válidas en esta sucursal.",
                        key=f"pri_import_confirm_{branch_id}_{selected_type}",
                    )
                    if st.button(
                        "Procesar importación",
                        key=f"pri_import_run_{branch_id}_{selected_type}",
                        disabled=not confirmed or not valid or not coverage_valid or not catalog_permissions_ready,
                        type="primary",
                    ):
                        try:
                            result = _execute_import(
                                supabase,
                                principal,
                                branch_id,
                                uploaded.name,
                                selected_type,
                                valid,
                                validation_errors,
                                file_hash=sha256(uploaded.getvalue()).hexdigest(),
                                coverage_start=coverage_start,
                                coverage_end=coverage_end,
                            )
                            if result["status"] == "duplicate":
                                st.warning(
                                    f"Archivo ya completado: PRI lo registró en la "
                                    f"importación #{result['import_id']}. "
                                    "No se escribieron filas nuevas."
                                )
                            elif result["status"] == "recovery_required":
                                st.error(
                                    f"Este archivo ya tiene una importación "
                                    f"{result['previous_status']} (#{result['import_id']}). "
                                    "PRI bloqueó la repetición para evitar duplicar filas. "
                                    "Concilia los registros guardados y prepara un archivo "
                                    "corregido que contenga únicamente las filas pendientes "
                                    "o rechazadas; no vuelvas a subir el archivo original."
                                )
                            elif result["status"] == "manual_intervention":
                                st.error(
                                    f"PRI encontró una importación previa en estado "
                                    f"'{result['previous_status'] or 'desconocido'}' "
                                    f"(#{result['import_id']}). No es posible confirmar "
                                    "qué filas quedaron guardadas. No se reintentó el archivo; "
                                    "requiere revisión del historial y de los datos de la sucursal."
                                )
                            elif result["status"] == "completed":
                                st.success(
                                    f"Importación #{result['import_id']} completada: "
                                    f"{result['processed']:,} filas guardadas sin errores."
                                )
                            elif result["status"] == "partial":
                                st.warning(
                                    f"Importación #{result['import_id']} parcial: "
                                    f"{result['processed']:,} filas guardadas y "
                                    f"{result['failed']:,} con errores."
                                )
                            else:
                                st.error(
                                    f"Importación #{result['import_id']} fallida. "
                                    "Ninguna fila pudo guardarse."
                                )
                            if not result.get("idempotency_enabled", False):
                                st.warning(
                                    "La protección contra archivos repetidos aún no está "
                                    "activada en la base de datos. Aplica la migración "
                                    "PRI de idempotencia para habilitarla."
                                )
                            st.rerun()
                        except Exception:
                            st.error(
                                "No se pudo completar la importación. "
                                "Verifica permisos, productos y restricciones de la sucursal."
                            )
                except ValueError as error:
                    st.error(str(error))
    else:
        st.caption(
            "Tu rol puede consultar el historial, pero no tiene permisos suficientes "
            "para importar datos en esta sucursal."
        )

    st.divider()
    st.subheader("Historial de importaciones")
    try:
        history = _history(supabase, branch_id)
    except Exception:
        st.error("No se pudo consultar el historial de importaciones.")
        return
    if not history:
        st.info("Todavía no hay importaciones registradas para esta sucursal.")
        return

    _render_recovery_controls(supabase, principal, branch_id, history)

    notice = import_history_notice(len(history))
    if notice:
        st.caption(notice)
    history = history[:IMPORT_HISTORY_LIMIT]

    rows = [{
        "Archivo": item.get("file_name"),
        "Tipo": IMPORT_TYPES.get(item.get("import_type"), {}).get(
            "label", item.get("import_type")
        ),
        "Estado": {"pending": "Pendiente", "processing": "Procesando", "completed": "Completada", "partial": "Parcial", "failed": "Fallida"}.get(item.get("status"), item.get("status")),
        "Filas guardadas": item.get("rows_processed", 0),
        "Filas con error": item.get("rows_failed", 0),
        "Período declarado": (
            f"{item.get('coverage_start')} → {item.get('coverage_end')}"
            if item.get("import_type") == "daily_sales"
            and item.get("coverage_start") and item.get("coverage_end")
            else "—"
        ),
        "Fecha": item.get("created_at"),
    } for item in history]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    with st.expander("Ver detalles de errores"):
        for item in history:
            details = item.get("error_details") or []
            if details:
                st.markdown(f"**{item.get('file_name')} · Importación #{item.get('id')}**")
                st.dataframe(pd.DataFrame(details), use_container_width=True, hide_index=True)

    st.caption(
        "Los archivos se procesan en memoria y no se conservan como archivos. "
        "PRI almacena el historial, los contadores y hasta 100 detalles de error. "
        "Las ventas diarias conservan una evidencia inmutable por fila vinculada a su importación; "
        "el período declarado es una manifestación del usuario, no una certificación del POS/ERP. "
        "Las ventas individuales se registran por ticket mediante una operación atómica: "
        "si una línea falla, el ticket completo se revierte."
    )