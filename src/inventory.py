"""Permission-aware inventory operations for PRI customer workspaces.

Uses only the current authenticated Supabase client. PostgreSQL RLS is the
final authorization boundary for every read and upsert.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd
import streamlit as st

from src.pri_ai_core.security import has_permission


def _branch_label(branch: dict[str, Any]) -> str:
    return f"{branch.get('name') or 'Sucursal'} · #{branch['id']}"


def _quantity(value: Any, label: str) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{label} debe ser un número válido.") from None
    if not number.is_finite() or number < 0:
        raise ValueError(f"{label} no puede ser negativo ni estar vacío.")
    if number > Decimal("999999999999"):
        raise ValueError(f"{label} supera el máximo permitido.")
    return number


def validate_inventory_payload(
    stock_quantity: Any,
    minimum_stock: Any,
) -> dict[str, Decimal]:
    """Validate non-negative stock values before sending them to Postgres."""
    return {
        "stock_quantity": _quantity(stock_quantity, "La existencia"),
        "minimum_stock": _quantity(minimum_stock, "El stock mínimo"),
    }


def _load_branch_inventory(supabase, branch_id: int) -> tuple[list[dict], list[dict]]:
    inventory_response = (
        supabase.table("inventory")
        .select("id, supermarket_id, product_id, stock_quantity, minimum_stock, updated_at")
        .eq("supermarket_id", branch_id)
        .order("updated_at", desc=True)
        .limit(5000)
        .execute()
    )
    product_response = (
        supabase.table("products")
        .select("id, name, sku, unit, is_active")
        .eq("supermarket_id", branch_id)
        .order("name")
        .limit(5000)
        .execute()
    )
    inventory = inventory_response.data or []
    products = product_response.data or []
    if not isinstance(inventory, list) or not isinstance(products, list):
        raise ValueError("Supabase devolvió una respuesta no válida.")
    return inventory, products


def _render_stock_form(supabase, branch: dict[str, Any], products: list[dict]) -> None:
    branch_id = int(branch["id"])
    if not products:
        st.info("No hay productos activos disponibles para registrar existencias.")
        return

    product_by_label = {
        f"{item.get('name') or 'Producto'}"
        f"{' · ' + str(item.get('sku')) if item.get('sku') else ''}"
        f" · #{item['id']}": item
        for item in products
    }
    with st.expander("＋ Registrar o ajustar existencias", expanded=False):
        with st.form(f"pri_inventory_form_{branch_id}"):
            selected_label = st.selectbox(
                "Producto",
                list(product_by_label),
                key=f"pri_inventory_product_{branch_id}",
            )
            product = product_by_label[selected_label]
            existing = (
                supabase.table("inventory")
                .select("stock_quantity, minimum_stock")
                .eq("supermarket_id", branch_id)
                .eq("product_id", int(product["id"]))
                .limit(1)
                .execute()
            )
            existing_rows = existing.data or []
            current = existing_rows[0] if existing_rows else {}
            current_stock = float(current.get("stock_quantity") or 0)
            current_minimum = float(current.get("minimum_stock") or 0)
            stock = st.number_input(
                "Existencia actual",
                min_value=0.0,
                value=current_stock,
                step=1.0,
                format="%.3f",
            )
            minimum = st.number_input(
                "Stock mínimo",
                min_value=0.0,
                value=current_minimum,
                step=1.0,
                format="%.3f",
            )
            submitted = st.form_submit_button(
                "Guardar inventario",
                use_container_width=True,
            )
        if submitted:
            try:
                values = validate_inventory_payload(stock, minimum)
                payload = {
                    "supermarket_id": branch_id,
                    "product_id": int(product["id"]),
                    "stock_quantity": str(values["stock_quantity"]),
                    "minimum_stock": str(values["minimum_stock"]),
                }
                (
                    supabase.table("inventory")
                    .upsert(
                        payload,
                        on_conflict="supermarket_id,product_id",
                    )
                    .execute()
                )
                st.success("Existencias actualizadas correctamente.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))
            except Exception:
                st.error(
                    "No se pudo guardar el inventario. Verifica tus permisos "
                    "y que el producto pertenezca a esta sucursal."
                )


def render_inventory_page(
    supabase,
    principal: dict,
    selected_branches: list[dict[str, Any]],
) -> None:
    """Render stock levels and permission-guarded stock adjustments."""
    st.subheader("Inventario y niveles de reposición")
    visible_branches = [
        branch for branch in selected_branches
        if isinstance(branch, dict)
        and branch.get("id") is not None
        and has_permission(
            principal, "inventory.read", branch_id=int(branch["id"])
        )
    ]
    if not visible_branches:
        st.info("Tu rol no tiene permiso para consultar inventario en este alcance.")
        return

    branch_labels = {_branch_label(branch): branch for branch in visible_branches}
    if len(visible_branches) > 1:
        selected_label = st.selectbox(
            "Sucursal de inventario",
            list(branch_labels),
            key="pri_inventory_branch",
        )
        branch = branch_labels[selected_label]
    else:
        branch = visible_branches[0]
        st.caption("Sucursal: " + _branch_label(branch))

    branch_id = int(branch["id"])
    can_update = has_permission(
        principal, "inventory.update", branch_id=branch_id
    )
    try:
        inventory, products = _load_branch_inventory(supabase, branch_id)
    except Exception:
        st.error("No se pudo cargar el inventario de esta sucursal.")
        return

    if can_update:
        _render_stock_form(
            supabase,
            branch,
            [item for item in products if item.get("is_active") is True],
        )

    product_by_id = {int(item["id"]): item for item in products}
    rows = []
    for item in inventory:
        product = product_by_id.get(int(item["product_id"]))
        if product is None:
            # Do not expose a product record that is not visible in this branch.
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

    if not rows:
        st.info("Todavía no hay existencias registradas para esta sucursal.")
        return

    frame = pd.DataFrame(rows)
    low_stock = int((frame["Estado"] == "Reponer").sum())
    a, b, c = st.columns(3)
    a.metric("Productos con inventario", f"{len(frame):,}")
    b.metric("Alertas de reposición", f"{low_stock:,}")
    c.metric("Disponibles", f"{len(frame) - low_stock:,}")
    st.dataframe(frame, use_container_width=True, hide_index=True)
    if not can_update:
        st.caption("Tu rol tiene acceso de consulta; no puede modificar existencias.")
    st.caption(
        "Los cambios actualizan la existencia y el mínimo de reposición. "
        "El historial de movimientos y ajustes por motivo se implementará "
        "cuando PRI incorpore el libro de movimientos de inventario."
    )
