"""Permission-aware inventory and append-only stock movement ledger."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd
import streamlit as st

from src.db_pagination import fetch_all_pages
from src.pri_ai_core.security import has_permission
from src.number_format import format_decimal, parse_localized_decimal


MOVEMENT_HISTORY_LIMIT = 100


MOVEMENT_LABELS = {
    "entry": "Entrada",
    "exit": "Salida",
    "adjustment": "Ajuste",
    "opening_balance": "Saldo inicial",
}


def movement_history_notice(row_count: int) -> str | None:
    """Disclose when the UI is showing only the newest movement rows."""
    if row_count > MOVEMENT_HISTORY_LIMIT:
        return (
            f"Se muestran los {MOVEMENT_HISTORY_LIMIT} movimientos más recientes. "
            "Los movimientos anteriores permanecen guardados."
        )
    return None


def _branch_label(branch: dict[str, Any]) -> str:
    return f"{branch.get('name') or 'Sucursal'} · #{branch['id']}"


def _quantity(value: Any, label: str) -> Decimal:
    number = parse_localized_decimal(value, label)
    if abs(number) > Decimal("999999999999"):
        raise ValueError(f"{label} supera el máximo permitido.")
    return number


def validate_inventory_payload(stock_quantity: Any, minimum_stock: Any) -> dict[str, Decimal]:
    """Validate non-negative stock values (kept for CSV import compatibility)."""
    stock = _quantity(stock_quantity, "La existencia")
    minimum = _quantity(minimum_stock, "El stock mínimo")
    if stock < 0 or minimum < 0:
        raise ValueError("La existencia y el stock mínimo no pueden ser negativos.")
    return {"stock_quantity": stock, "minimum_stock": minimum}


def validate_movement_payload(
    movement_type: str,
    quantity: Any,
    reason: Any,
    reference: Any = None,
) -> dict[str, Any]:
    """Normalize a movement; exits are stored as negative stock deltas."""
    if movement_type not in {"entry", "exit", "adjustment"}:
        raise ValueError("Selecciona un tipo de movimiento válido.")
    amount = _quantity(quantity, "La cantidad")
    if movement_type in {"entry", "exit"} and amount <= 0:
        raise ValueError("La cantidad debe ser mayor que cero.")
    if movement_type == "adjustment" and amount == 0:
        raise ValueError("El ajuste debe ser distinto de cero.")
    note = str(reason or "").strip()
    if not 3 <= len(note) <= 500:
        raise ValueError("El motivo debe tener entre 3 y 500 caracteres.")
    ref = str(reference or "").strip() or None
    if ref is not None and len(ref) > 160:
        raise ValueError("La referencia no puede superar 160 caracteres.")
    delta = -amount if movement_type == "exit" else amount
    return {
        "movement_type": movement_type,
        "quantity_delta": delta,
        "reason": note,
        "reference": ref,
    }


def calculate_stock_after(stock_before: Any, quantity_delta: Any) -> Decimal:
    """Pure stock arithmetic used by tests and client-side validation."""
    before = _quantity(stock_before, "La existencia actual")
    delta = _quantity(quantity_delta, "El movimiento")
    if before < 0:
        raise ValueError("La existencia actual no puede ser negativa.")
    after = before + delta
    if after < 0:
        raise ValueError("El movimiento no puede dejar existencias negativas.")
    return after


def _load_branch_inventory(supabase, branch_id: int) -> tuple[list[dict], list[dict], list[dict]]:
    inventory = fetch_all_pages(
        supabase.table("inventory")
        .select("id, supermarket_id, product_id, stock_quantity, minimum_stock, updated_at")
        .eq("supermarket_id", branch_id)
        .order("updated_at", desc=True),
        page_size=1000,
    )
    products = fetch_all_pages(
        supabase.table("products")
        .select("id, name, sku, unit, is_active")
        .eq("supermarket_id", branch_id)
        .order("name"),
        page_size=1000,
    )
    movement_response = (
        supabase.table("inventory_movements")
        .select("id, product_id, movement_type, quantity_delta, stock_before, stock_after, reason, reference, created_at")
        .eq("supermarket_id", branch_id)
        .order("created_at", desc=True)
        .order("id", desc=True)
        .limit(MOVEMENT_HISTORY_LIMIT + 1)
        .execute()
    )
    movements = movement_response.data or []
    if not isinstance(movements, list):
        raise ValueError("Supabase devolvió un historial de movimientos no válido.")
    return inventory, products, movements


def _product_options(products: list[dict]) -> dict[str, dict]:
    return {
        f"{item.get('name') or 'Producto'}"
        f"{' · ' + str(item.get('sku')) if item.get('sku') else ''}"
        f" · #{item['id']}": item
        for item in products
        if item.get("is_active") is True
    }


def _render_movement_form(supabase, branch_id: int, products: list[dict]) -> None:
    options = _product_options(products)
    if not options:
        st.info("No hay productos activos para registrar movimientos.")
        return
    with st.expander("＋ Registrar movimiento de inventario", expanded=False):
        label = st.selectbox(
            "Producto",
            list(options),
            key=f"pri_movement_product_{branch_id}",
        )
        movement_type = st.selectbox(
            "Tipo de movimiento",
            ["entry", "exit", "adjustment"],
            format_func=lambda value: MOVEMENT_LABELS[value],
            key=f"pri_movement_type_{branch_id}",
        )
        with st.form(f"pri_inventory_movement_{branch_id}"):
            quantity = st.text_input(
                "Cantidad (en ajustes usa negativo para disminuir)",
                value="1",
                placeholder="Ej. 1,000 o 1.50",
                help="Usa coma para miles y punto para decimales. También se acepta 1.000,50.",
                key=f"pri_movement_quantity_{branch_id}_{movement_type}",
            )
            reason = st.text_area("Motivo", max_chars=500, key=f"pri_movement_reason_{branch_id}")
            reference = st.text_input("Referencia (opcional)", max_chars=160, key=f"pri_movement_reference_{branch_id}")
            submitted = st.form_submit_button("Registrar movimiento", use_container_width=True)
        if submitted:
            try:
                values = validate_movement_payload(movement_type, quantity, reason, reference)
                payload = {
                    "supermarket_id": branch_id,
                    "product_id": int(options[label]["id"]),
                    "movement_type": values["movement_type"],
                    "quantity_delta": str(values["quantity_delta"]),
                    "reason": values["reason"],
                    "reference": values["reference"],
                }
                supabase.table("inventory_movements").insert(payload).execute()
                st.success("Movimiento registrado y existencias actualizadas.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))
            except Exception:
                st.error(
                    "No se pudo registrar el movimiento. Verifica tus permisos, "
                    "el producto y que la salida no supere las existencias."
                )


def _render_minimum_stock_form(
    supabase, branch_id: int, products: list[dict], inventory_rows: list[dict]
) -> None:
    options = _product_options(products)
    if not options:
        return
    current_by_product = {
        int(row["product_id"]): float(row.get("minimum_stock") or 0)
        for row in inventory_rows
    }
    with st.expander("⚙ Configurar mínimos de reposición", expanded=False):
        label = st.selectbox(
            "Producto",
            list(options),
            key=f"pri_minimum_product_{branch_id}",
        )
        product_id = int(options[label]["id"])
        current_minimum = current_by_product.get(product_id, 0.0)
        with st.form(f"pri_inventory_minimum_{branch_id}_{product_id}"):
            st.caption(f"Mínimo configurado actualmente: {format_decimal(current_minimum)}")
            minimum = st.text_input(
                "Nuevo stock mínimo",
                value=format_decimal(current_minimum),
                placeholder="Ej. 1,000 o 1.50",
                help="Usa coma para miles y punto para decimales.",
                key=f"pri_minimum_value_{branch_id}_{product_id}",
            )
            submitted = st.form_submit_button("Guardar mínimo", use_container_width=True)
        if submitted:
            try:
                payload = {
                    "supermarket_id": branch_id,
                    "product_id": product_id,
                    "minimum_stock": str(validate_inventory_payload(0, minimum)["minimum_stock"]),
                }
                supabase.table("inventory").upsert(
                    payload, on_conflict="supermarket_id,product_id"
                ).execute()
                st.success("Stock mínimo actualizado.")
                st.rerun()
            except Exception:
                st.error("No se pudo actualizar el mínimo de reposición.")



def _load_inventory_lots(supabase, branch_id: int) -> list[dict]:
    response = (supabase.table("inventory_lots")
        .select("id, product_id, lot_code, lot_type, production_date, expiry_date, initial_quantity, remaining_quantity, supplier_name")
        .eq("supermarket_id", branch_id).order("expiry_date").limit(2000).execute())
    rows = response.data or []
    if not isinstance(rows, list):
        raise ValueError("Supabase devolvió lotes no válidos.")
    return rows


def _render_lot_tracking(supabase, branch_id: int, products: list[dict], lots: list[dict], can_update: bool) -> None:
    st.subheader("Lotes, producción y vencimientos")
    product_by_id = {int(item["id"]): item for item in products}
    today = pd.Timestamp.now(tz="UTC").date()
    rows = []
    for lot in lots:
        expiry = pd.to_datetime(lot.get("expiry_date"), errors="coerce")
        days_left = (expiry.date() - today).days if not pd.isna(expiry) else None
        product = product_by_id.get(int(lot["product_id"]), {})
        rows.append({
            "Producto": product.get("name") or f"Producto #{lot['product_id']}",
            "Lote": lot.get("lot_code"),
            "Tipo": {"raw_material": "Materia prima", "in_process": "En proceso", "finished_product": "Producto terminado"}.get(lot.get("lot_type"), lot.get("lot_type")),
            "Producción": lot.get("production_date") or "—",
            "Vencimiento": lot.get("expiry_date"),
            "Días restantes": days_left if days_left is not None else "—",
            "Cantidad inicial": format_decimal(lot.get("initial_quantity") or 0),
            "Saldo del lote": format_decimal(lot.get("remaining_quantity") or 0),
            "Proveedor": lot.get("supplier_name") or "—",
        })
    if rows:
        expired = sum(isinstance(row["Días restantes"], int) and row["Días restantes"] < 0 for row in rows)
        soon = sum(isinstance(row["Días restantes"], int) and 0 <= row["Días restantes"] <= 7 for row in rows)
        a, b, c = st.columns(3)
        a.metric("Lotes registrados", f"{len(rows):,}")
        b.metric("Vencidos", f"{expired:,}")
        c.metric("Vencen en 7 días", f"{soon:,}")
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    else:
        st.info("Todavía no hay lotes registrados para esta sucursal.")
    if not can_update:
        st.caption("Tu rol puede consultar los lotes, pero no registrar nuevos.")
        return
    options = _product_options(products)
    if not options:
        st.info("Primero registra los productos en el catálogo.")
        return
    with st.expander("＋ Registrar lote de inventario", expanded=False):
        label = st.selectbox("Producto del lote", list(options), key=f"pri_lot_product_{branch_id}")
        with st.form(f"pri_inventory_lot_form_{branch_id}"):
            lot_code = st.text_input("Código de lote", max_chars=80)
            lot_type = st.selectbox("Tipo de lote", ["raw_material", "in_process", "finished_product"],
                format_func=lambda value: {"raw_material": "Materia prima", "in_process": "En proceso", "finished_product": "Producto terminado"}[value])
            col1, col2 = st.columns(2)
            production_date = col1.date_input("Fecha de producción / elaboración")
            expiry_date = col2.date_input("Fecha de vencimiento")
            quantity = st.text_input("Cantidad recibida / producida", value="1")
            supplier = st.text_input("Proveedor (si aplica)", max_chars=160)
            submitted = st.form_submit_button("Guardar lote", use_container_width=True)
        if submitted:
            try:
                code = str(lot_code or "").strip()
                if not 1 <= len(code) <= 80:
                    raise ValueError("El código de lote es obligatorio (máximo 80 caracteres).")
                if expiry_date < production_date:
                    raise ValueError("El vencimiento no puede ser anterior a la fecha de producción.")
                amount = _quantity(quantity, "La cantidad")
                if amount <= 0:
                    raise ValueError("La cantidad debe ser mayor que cero.")
                supabase.table("inventory_lots").insert({
                    "supermarket_id": branch_id, "product_id": int(options[label]["id"]),
                    "lot_code": code, "lot_type": lot_type,
                    "production_date": production_date.isoformat(), "expiry_date": expiry_date.isoformat(),
                    "initial_quantity": str(amount), "remaining_quantity": str(amount),
                    "supplier_name": str(supplier or "").strip() or None,
                }).execute()
                st.success("Lote registrado.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))
            except Exception:
                st.error("No se pudo registrar el lote. Verifica permisos, producto y que el código no esté duplicado.")

def render_inventory_page(
    supabase,
    principal: dict,
    selected_branches: list[dict[str, Any]],
) -> None:
    """Render stock levels and an append-only movement history."""
    st.subheader("Inventario y movimientos")
    visible_branches = [
        branch for branch in selected_branches
        if isinstance(branch, dict)
        and branch.get("id") is not None
        and has_permission(principal, "inventory.read", branch_id=int(branch["id"]))
    ]
    if not visible_branches:
        st.info("Tu rol no tiene permiso para consultar inventario en este alcance.")
        return

    branch_labels = {_branch_label(branch): branch for branch in visible_branches}
    if len(visible_branches) > 1:
        selected_label = st.selectbox(
            "Sucursal de inventario", list(branch_labels), key="pri_inventory_branch"
        )
        branch = branch_labels[selected_label]
    else:
        branch = visible_branches[0]
        st.caption("Sucursal: " + _branch_label(branch))

    branch_id = int(branch["id"])
    can_update = has_permission(principal, "inventory.update", branch_id=branch_id)
    try:
        inventory, products, movements = _load_branch_inventory(supabase, branch_id)
    except Exception:
        st.error("No se pudo cargar el inventario y su historial.")
        return

    if can_update:
        _render_movement_form(supabase, branch_id, products)
        _render_minimum_stock_form(supabase, branch_id, products, inventory)
    try:
        lots = _load_inventory_lots(supabase, branch_id)
        _render_lot_tracking(supabase, branch_id, products, lots, can_update)
    except Exception:
        st.error("No se pudo cargar el control de lotes y vencimientos. Verifica que la migración de PRI FoodTrace esté aplicada.")

    product_by_id = {int(item["id"]): item for item in products}
    rows = []
    for item in inventory:
        product = product_by_id.get(int(item["product_id"]))
        if product is None:
            continue
        stock = _quantity(item.get("stock_quantity") or 0, "La existencia")
        minimum = _quantity(item.get("minimum_stock") or 0, "El stock mínimo")
        rows.append({
            "Producto": product.get("name"),
            "SKU": product.get("sku") or "—",
            "Unidad": product.get("unit") or "—",
            "Existencia": format_decimal(stock),
            "Stock mínimo": format_decimal(minimum),
            "Estado": "Reponer" if stock <= minimum else "Disponible",
            "Última actualización": item.get("updated_at"),
        })

    st.subheader("Existencias actuales")
    if rows:
        frame = pd.DataFrame(rows)
        low_stock = int((frame["Estado"] == "Reponer").sum())
        a, b, c = st.columns(3)
        a.metric("Productos con inventario", f"{len(frame):,}")
        b.metric("Alertas de reposición", f"{low_stock:,}")
        c.metric("Disponibles", f"{len(frame) - low_stock:,}")
        st.dataframe(frame, use_container_width=True, hide_index=True)
    else:
        st.info("Todavía no hay existencias registradas para esta sucursal.")

    st.subheader("Historial de movimientos")
    if movements:
        notice = movement_history_notice(len(movements))
        if notice:
            st.caption(notice)
        history = []
        for item in movements[:MOVEMENT_HISTORY_LIMIT]:
            product = product_by_id.get(int(item["product_id"]), {})
            history.append({
                "Fecha": item.get("created_at"),
                "Producto": product.get("name") or f"Producto #{item['product_id']}",
                "Tipo": MOVEMENT_LABELS.get(item.get("movement_type"), item.get("movement_type")),
                "Variación": format_decimal(item.get("quantity_delta") or 0),
                "Antes": format_decimal(item.get("stock_before") or 0),
                "Después": format_decimal(item.get("stock_after") or 0),
                "Motivo": item.get("reason"),
                "Referencia": item.get("reference") or "—",
            })
        st.dataframe(pd.DataFrame(history), use_container_width=True, hide_index=True)
    else:
        st.info("Aún no hay movimientos registrados en esta sucursal.")

    if not can_update:
        st.caption("Tu rol tiene acceso de consulta; no puede registrar movimientos ni cambiar mínimos.")
    st.caption(
        "El historial es acumulativo: cada movimiento conserva el saldo anterior y posterior. "
        "Las importaciones y ajustes directos de inventario también quedan reflejados como movimientos."
    )
