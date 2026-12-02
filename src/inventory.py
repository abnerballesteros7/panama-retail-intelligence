"""Permission-aware inventory and append-only stock movement ledger."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd
import streamlit as st

from src.db_pagination import fetch_all_pages
from src.pri_ai_core.security import has_permission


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
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{label} debe ser un número válido.") from None
    if not number.is_finite():
        raise ValueError(f"{label} debe ser un número válido.")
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
            quantity = st.number_input(
                "Cantidad (en ajustes usa negativo para disminuir)",
                min_value=-999999999999.0 if movement_type == "adjustment" else 0.001,
                max_value=999999999999.0,
                value=1.0,
                step=1.0,
                format="%.3f",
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
            st.caption(f"Mínimo configurado actualmente: {current_minimum:g}")
            minimum = st.number_input(
                "Nuevo stock mínimo",
                min_value=0.0,
                value=current_minimum,
                step=1.0,
                format="%.3f",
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

    product_by_id = {int(item["id"]): item for item in products}
    rows = []
    for item in inventory:
        product = product_by_id.get(int(item["product_id"]))
        if product is None:
            continue
        stock = float(item.get("stock_quantity") or 0)
        minimum = float(item.get("minimum_stock") or 0)
        rows.append({
            "Producto": product.get("name"),
            "SKU": product.get("sku") or "—",
            "Unidad": product.get("unit") or "—",
            "Existencia": stock,
            "Stock mínimo": minimum,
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
                "Variación": float(item.get("quantity_delta") or 0),
                "Antes": float(item.get("stock_before") or 0),
                "Después": float(item.get("stock_after") or 0),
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
