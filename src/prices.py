"""Permission-aware price history for PRI customer workspaces.

Prices are append-only history records for normal operations: a new price
creates a new dated row. Corrections to an existing row require prices.update.
All database operations use the authenticated Supabase client and RLS.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd
import streamlit as st

from src.pri_ai_core.security import has_permission


PRICE_COLUMNS = "id, supermarket_id, product_id, price, recorded_at, source"
PRODUCT_COLUMNS = "id, name, sku, is_active"


def validate_price(value: Any) -> Decimal:
    """Return a positive, finite price with at most four decimal places."""
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("El precio debe ser un número válido.") from None
    if not amount.is_finite() or amount <= 0:
        raise ValueError("El precio debe ser mayor que cero.")
    if amount > Decimal("999999999999.9999"):
        raise ValueError("El precio supera el máximo permitido.")
    if max(0, -amount.as_tuple().exponent) > 4:
        raise ValueError("El precio admite como máximo cuatro decimales.")
    return amount


def _branch_label(branch: dict[str, Any]) -> str:
    return f"{branch.get('name') or 'Sucursal'} · #{branch['id']}"


def _load_branch_data(supabase, branch_id: int) -> tuple[list[dict], list[dict]]:
    history_response = (
        supabase.table("price_history")
        .select(PRICE_COLUMNS)
        .eq("supermarket_id", branch_id)
        .order("recorded_at", desc=True)
        .limit(2000)
        .execute()
    )
    product_response = (
        supabase.table("products")
        .select(PRODUCT_COLUMNS)
        .eq("supermarket_id", branch_id)
        .order("name")
        .limit(5000)
        .execute()
    )
    history = history_response.data or []
    products = product_response.data or []
    if not isinstance(history, list) or not isinstance(products, list):
        raise ValueError("Supabase devolvió una respuesta no válida.")
    return history, products


def _render_create_form(supabase, branch: dict, products: list[dict]) -> None:
    if not products:
        st.info("No hay productos activos disponibles para registrar precios.")
        return
    branch_id = int(branch["id"])
    by_label = {
        f"{item.get('name') or 'Producto'}"
        f"{' · ' + str(item.get('sku')) if item.get('sku') else ''}"
        f" · #{item['id']}": item
        for item in products
    }
    with st.expander("＋ Registrar nuevo precio", expanded=False):
        with st.form(f"pri_price_create_{branch_id}", clear_on_submit=True):
            selected = st.selectbox("Producto", list(by_label))
            amount = st.number_input(
                "Precio de venta (USD)",
                min_value=0.0001,
                value=0.01,
                step=0.01,
                format="%.4f",
            )
            source = st.selectbox(
                "Origen del registro",
                ["manual", "pos", "supplier", "csv"],
                format_func=lambda value: {
                    "manual": "Registro manual",
                    "pos": "Sistema de punto de venta",
                    "supplier": "Proveedor",
                    "csv": "Importación CSV",
                }[value],
            )
            submitted = st.form_submit_button("Guardar precio", use_container_width=True)
        if submitted:
            try:
                price = validate_price(amount)
                product = by_label[selected]
                (
                    supabase.table("price_history")
                    .insert({
                        "supermarket_id": branch_id,
                        "product_id": int(product["id"]),
                        "price": str(price),
                        "source": source,
                    })
                    .execute()
                )
                st.success("Nuevo precio registrado en el historial.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))
            except Exception:
                st.error(
                    "No se pudo registrar el precio. Verifica el permiso "
                    "prices.create y que el producto pertenezca a esta sucursal."
                )


def _render_update_form(supabase, branch_id: int, history: list[dict], products: list[dict]) -> None:
    if not history:
        return
    product_by_id = {int(item["id"]): item for item in products}
    choices = {}
    for row in history:
        product = product_by_id.get(int(row["product_id"]))
        product_name = product.get("name", "Producto") if product else "Producto"
        label = (
            f"{product_name} · {float(row['price']):,.4f} USD"
            f" · {row.get('recorded_at', '')} · #{row['id']}"
        )
        choices[label] = row
    with st.expander("Editar registro de precio existente", expanded=False):
        with st.form(f"pri_price_update_{branch_id}"):
            selected = st.selectbox("Registro", list(choices))
            current = choices[selected]
            amount = st.number_input(
                "Precio corregido (USD)",
                min_value=0.0001,
                value=float(current["price"]),
                step=0.01,
                format="%.4f",
            )
            source = st.selectbox(
                "Origen",
                ["manual", "pos", "supplier", "csv"],
                index=["manual", "pos", "supplier", "csv"].index(
                    current.get("source")
                    if current.get("source") in {"manual", "pos", "supplier", "csv"}
                    else "manual"
                ),
            )
            submitted = st.form_submit_button("Actualizar registro", use_container_width=True)
        if submitted:
            try:
                price = validate_price(amount)
                (
                    supabase.table("price_history")
                    .update({"price": str(price), "source": source})
                    .eq("id", int(current["id"]))
                    .eq("supermarket_id", branch_id)
                    .execute()
                )
                st.success("Registro de precio actualizado.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))
            except Exception:
                st.error("No se pudo actualizar el registro. Verifica tus permisos.")


def render_prices_page(
    supabase,
    principal: dict,
    selected_branches: list[dict[str, Any]],
) -> None:
    """Render price history and permitted price-record operations."""
    st.subheader("Gestión e historial de precios")
    readable = [
        branch for branch in selected_branches
        if isinstance(branch, dict)
        and branch.get("id") is not None
        and has_permission(principal, "prices.read", branch_id=int(branch["id"]))
    ]
    if not readable:
        st.info("Tu rol no tiene permiso para consultar precios en este alcance.")
        return

    labels = {_branch_label(branch): branch for branch in readable}
    if len(readable) > 1:
        selected = st.selectbox(
            "Sucursal de precios", list(labels), key="pri_prices_branch"
        )
        branch = labels[selected]
    else:
        branch = readable[0]
        st.caption("Sucursal: " + _branch_label(branch))

    branch_id = int(branch["id"])
    can_create = has_permission(principal, "prices.create", branch_id=branch_id)
    can_update = has_permission(principal, "prices.update", branch_id=branch_id)
    try:
        history, products = _load_branch_data(supabase, branch_id)
    except Exception:
        st.error("No se pudo cargar el historial de precios de esta sucursal.")
        return

    active_products = [
        item for item in products if item.get("is_active") is True
    ]
    if can_create:
        _render_create_form(supabase, branch, active_products)
    if can_update:
        _render_update_form(supabase, branch_id, history, products)

    product_by_id = {int(item["id"]): item for item in products}
    rows = []
    for record in history:
        product = product_by_id.get(int(record["product_id"]))
        if product is None:
            continue
        rows.append({
            "Producto": product.get("name") or "Producto",
            "SKU": product.get("sku") or "—",
            "Precio (USD)": float(record["price"]),
            "Fecha de registro": record.get("recorded_at"),
            "Origen": record.get("source") or "—",
        })

    if not rows:
        st.info("Todavía no hay registros de precios para esta sucursal.")
        return

    frame = pd.DataFrame(rows)
    st.metric("Registros de precios", f"{len(frame):,}")
    st.dataframe(frame, use_container_width=True, hide_index=True)
    if not can_create and not can_update:
        st.caption("Tu rol tiene acceso de consulta; no puede modificar precios.")
    st.caption(
        "Cada nuevo precio se conserva como un registro histórico. "
        "Las correcciones de registros existentes requieren prices.update."
    )
