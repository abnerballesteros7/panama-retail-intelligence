"""Permission-aware product catalog for PRI customer workspaces.

All reads and writes use the caller's authenticated Supabase client.
PostgreSQL RLS remains the final authorization boundary.
"""
from __future__ import annotations

from typing import Any

import streamlit as st

from src.db_pagination import fetch_all_pages
from src.pri_ai_core.security import has_permission
from src.prices import validate_price
from src.barcode_scanner import render_barcode_scanner


PRODUCT_COLUMNS = (
    "id, supermarket_id, sku, barcode, name, brand, category, unit, "
    "is_active, created_at, updated_at"
)
PAGE_SIZES = (50, 100, 200)


def validate_product_payload(values: dict[str, Any]) -> dict[str, Any]:
    """Normalize and validate the editable product fields."""
    name = str(values.get("name") or "").strip()
    if not name:
        raise ValueError("El nombre del producto es obligatorio.")

    normalized: dict[str, Any] = {"name": name}
    for field in ("sku", "barcode", "brand", "category", "unit"):
        value = values.get(field)
        normalized[field] = str(value).strip() if value is not None else ""
        if len(normalized[field]) > 160:
            raise ValueError(f"El campo {field} supera el máximo permitido.")
        if not normalized[field]:
            normalized[field] = None

    if len(name) > 240:
        raise ValueError("El nombre supera el máximo permitido.")
    return normalized


def latest_price_map(records: list[dict[str, Any]]) -> dict[tuple[int, int], Any]:
    """Map (branch_id, product_id) to the newest price in descending history order."""
    latest: dict[tuple[int, int], Any] = {}
    for record in records:
        key = (int(record["supermarket_id"]), int(record["product_id"]))
        latest.setdefault(key, record.get("price"))
    return latest


def _format_price(value: Any) -> str:
    amount = f"{float(value):,.4f}".rstrip("0").rstrip(".")
    return f"$ {amount}"


def _branch_label(branch: dict[str, Any]) -> str:
    return f"{branch.get('name') or 'Sucursal'} · #{branch['id']}"


def _can(principal: dict, permission: str, branch_id: int) -> bool:
    return has_permission(principal, permission, branch_id=branch_id)


def _show_product_editor(
    supabase,
    principal: dict,
    product: dict[str, Any],
) -> None:
    """Show one editor only for the product explicitly selected by the user."""
    branch_id = int(product["supermarket_id"])
    product_id = int(product["id"])
    can_update = _can(principal, "products.update", branch_id)
    can_delete = _can(principal, "products.delete", branch_id)

    if not can_update and not can_delete:
        return

    with st.expander(f"Administrar: {product.get('name') or 'Producto'}"):
        if can_update:
            with st.form(f"pri_product_edit_{product_id}"):
                name = st.text_input("Nombre", value=product.get("name") or "")
                sku = st.text_input("SKU", value=product.get("sku") or "")
                barcode = st.text_input("Código de barras", value=product.get("barcode") or "")
                brand = st.text_input("Marca", value=product.get("brand") or "")
                category = st.text_input("Categoría", value=product.get("category") or "")
                unit = st.text_input("Unidad", value=product.get("unit") or "")
                active = st.checkbox(
                    "Producto activo",
                    value=product.get("is_active") is True,
                )
                submitted = st.form_submit_button(
                    "Guardar cambios",
                    use_container_width=True,
                )
            if submitted:
                try:
                    payload = validate_product_payload({
                        "name": name,
                        "sku": sku,
                        "barcode": barcode,
                        "brand": brand,
                        "category": category,
                        "unit": unit,
                    })
                    payload["is_active"] = active
                    (
                        supabase.table("products")
                        .update(payload)
                        .eq("id", product_id)
                        .eq("supermarket_id", branch_id)
                        .execute()
                    )
                    st.success("Producto actualizado.")
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
                except Exception:
                    st.error(
                        "No se pudo actualizar el producto. Verifica el SKU, "
                        "el código de barras y tus permisos."
                    )

        if can_delete:
            st.warning(
                "La eliminación es permanente y puede estar restringida "
                "si existen registros relacionados."
            )
            confirmed = st.checkbox(
                "Confirmo que deseo eliminar este producto",
                key=f"pri_product_delete_confirm_{product_id}",
            )
            if st.button(
                "Eliminar producto",
                key=f"pri_product_delete_{product_id}",
                disabled=not confirmed,
                type="secondary",
            ):
                try:
                    (
                        supabase.table("products")
                        .delete()
                        .eq("id", product_id)
                        .eq("supermarket_id", branch_id)
                        .execute()
                    )
                    st.success("Solicitud de eliminación procesada.")
                    st.rerun()
                except Exception:
                    st.error(
                        "No se pudo eliminar. Puede existir historial de ventas, "
                        "inventario o precios relacionado con este producto."
                    )


def _render_bulk_editor(
    supabase,
    principal: dict,
    page_products: list[dict[str, Any]],
    branch_names: dict[int, str],
) -> None:
    """Apply safe, permission-checked changes to selected products in one request per branch."""
    updatable = [
        item for item in page_products
        if _can(principal, "products.update", int(item["supermarket_id"]))
    ]
    if not updatable:
        return

    with st.expander("✦ Edición masiva", expanded=False):
        st.caption(
            "Selecciona una sucursal y modifica productos de esta página. "
            "Los campos vacíos no cambian; la operación se ejecuta en una sola sucursal y respeta RLS."
        )
        branch_options = sorted({
            int(item["supermarket_id"]) for item in updatable
        })
        branch_labels = {
            branch_id: branch_names.get(branch_id, f"Sucursal {branch_id}")
            for branch_id in branch_options
        }
        selected_branch_id = st.selectbox(
            "Sucursal para edición masiva",
            options=branch_options,
            format_func=lambda branch_id: branch_labels[branch_id],
            key="pri_products_bulk_branch",
        )
        branch_products = [
            item for item in updatable
            if int(item["supermarket_id"]) == int(selected_branch_id)
        ]
        label_to_product = {}
        for item in branch_products:
            product_id = int(item["id"])
            label = (
                f"{item.get('name') or 'Producto'} · "
                f"{item.get('sku') or 'Sin SKU'} · "
                f"#{product_id}"
            )
            label_to_product[label] = item

        with st.form("pri_products_bulk_edit_form"):
            selected_labels = st.multiselect(
                "Productos seleccionados",
                options=list(label_to_product),
                help="La selección está limitada a los productos de la página actual.",
            )
            col_a, col_b = st.columns(2)
            with col_a:
                new_category = st.text_input("Nueva categoría", placeholder="Vacío = sin cambios")
                new_brand = st.text_input("Nueva marca", placeholder="Vacío = sin cambios")
            with col_b:
                new_unit = st.text_input("Nueva unidad", placeholder="Vacío = sin cambios")
                active_action = st.selectbox(
                    "Estado",
                    ["Sin cambios", "Activar seleccionados", "Desactivar seleccionados"],
                )
            submitted = st.form_submit_button(
                "Aplicar cambios a seleccionados",
                use_container_width=True,
                type="primary",
            )

        if submitted:
            selected_products = [label_to_product[label] for label in selected_labels]
            payload: dict[str, Any] = {}
            for field, value in (
                ("category", new_category),
                ("brand", new_brand),
                ("unit", new_unit),
            ):
                clean_value = value.strip()
                if clean_value:
                    if len(clean_value) > 160:
                        st.error(f"El campo {field} supera el máximo permitido.")
                        return
                    payload[field] = clean_value
            if active_action != "Sin cambios":
                payload["is_active"] = active_action == "Activar seleccionados"

            if not selected_products:
                st.warning("Selecciona al menos un producto.")
            elif not payload:
                st.warning("Indica al menos un cambio para aplicar.")
            else:
                try:
                    branch_id = int(selected_branch_id)
                    product_ids = [int(item["id"]) for item in selected_products]
                    if not _can(principal, "products.update", branch_id):
                        raise PermissionError("No tienes permiso para actualizar esta sucursal.")
                    response = (
                        supabase.table("products")
                        .update(payload)
                        .in_("id", product_ids)
                        .eq("supermarket_id", branch_id)
                        .select("id")
                        .execute()
                    )
                    updated_rows = getattr(response, "data", None)
                    if not isinstance(updated_rows, list) or len(updated_rows) != len(product_ids):
                        st.error(
                            "PRI no pudo confirmar que todos los productos seleccionados "
                            "se actualizaron. Revisa el catálogo antes de repetir."
                        )
                        st.stop()
                    st.success(
                        f"Solicitud aplicada a {len(updated_rows):,} productos. "
                        "Actualiza el catálogo para ver los cambios."
                    )
                    st.rerun()
                except Exception:
                    st.error(
                        "No se pudieron aplicar todos los cambios. "
                        "Verifica permisos y restricciones de datos; revisa el catálogo antes de repetir."
                    )


def render_products_page(
    supabase,
    principal: dict,
    selected_branches: list[dict[str, Any]],
) -> None:
    """Render a searchable, paginated product catalog with bulk and single-item actions."""
    st.subheader("Catálogo de productos")
    branch_ids = [
        int(branch["id"])
        for branch in selected_branches
        if isinstance(branch, dict) and branch.get("id") is not None
    ]
    if not branch_ids:
        st.info("No hay sucursales disponibles para consultar productos.")
        return

    readable_ids = [
        branch_id for branch_id in branch_ids
        if _can(principal, "products.read", branch_id)
    ]
    price_readable_ids = [
        branch_id for branch_id in branch_ids
        if _can(principal, "prices.read", branch_id)
    ]
    creatable_branches = [
        branch for branch in selected_branches
        if branch.get("id") is not None
        and _can(principal, "products.create", int(branch["id"]))
    ]

    if readable_ids:
        render_barcode_scanner(
            supabase,
            principal,
            readable_ids,
            creatable_branches,
        )

    if creatable_branches:
        with st.expander("＋ Registrar producto", expanded=False):
            branch_by_label = {
                _branch_label(branch): branch for branch in creatable_branches
            }
            selected_branch_label = st.selectbox(
                "Sucursal",
                list(branch_by_label),
                key="pri_product_create_branch",
            )
            selected_branch = branch_by_label[selected_branch_label]
            selected_branch_id = int(selected_branch["id"])
            can_create_initial_price = _can(
                principal, "prices.create", selected_branch_id
            )
            with st.form("pri_product_create_form", clear_on_submit=True):
                name = st.text_input("Nombre *")
                sku = st.text_input("SKU")
                barcode = st.text_input(
                    "Código de barras",
                    value=str(st.session_state.get("pri_product_barcode_prefill") or ""),
                )
                brand = st.text_input("Marca")
                category = st.text_input("Categoría")
                unit = st.text_input("Unidad (ej. unidad, kg, litro)")
                initial_price_text = ""
                if can_create_initial_price:
                    initial_price_text = st.text_input(
                        "Precio de venta inicial (USD) · opcional",
                        placeholder="Ej. 1.50",
                        help=(
                            "Si lo completas, PRI registrará el precio inicial "
                            "en el historial de precios de esta sucursal."
                        ),
                    )
                else:
                    st.caption(
                        "Tu rol puede crear productos, pero no registrar precios. "
                        "Podrás añadir el precio desde el módulo Precios si tienes permiso."
                    )
                submitted = st.form_submit_button(
                    "Crear producto",
                    use_container_width=True,
                )
            if submitted:
                try:
                    payload = validate_product_payload({
                        "name": name,
                        "sku": sku,
                        "barcode": barcode,
                        "brand": brand,
                        "category": category,
                        "unit": unit,
                    })
                    initial_price = None
                    if initial_price_text.strip():
                        if not can_create_initial_price:
                            raise ValueError(
                                "Tu rol no tiene permiso para registrar el precio inicial."
                            )
                        initial_price = validate_price(initial_price_text.strip())

                    payload["supermarket_id"] = selected_branch_id
                    product_response = (
                        supabase.table("products")
                        .insert(payload)
                        .select("id")
                        .single()
                        .execute()
                    )
                    created_product = getattr(product_response, "data", None) or {}
                    product_id = created_product.get("id")
                    if product_id is None:
                        st.error(
                            "El producto pudo haberse creado, pero PRI no pudo "
                            "confirmar su identificador. Revisa el catálogo antes "
                            "de volver a intentarlo."
                        )
                        st.stop()

                    st.session_state.pop("pri_product_barcode_prefill", None)
                    initial_price_saved = False
                    if initial_price is not None:
                        try:
                            (
                                supabase.table("price_history")
                                .insert({
                                    "supermarket_id": selected_branch_id,
                                    "product_id": int(product_id),
                                    "price": str(initial_price),
                                    "source": "manual",
                                })
                                .execute()
                            )
                            initial_price_saved = True
                        except Exception:
                            st.warning(
                                "El producto se creó correctamente, pero no se "
                                "pudo guardar su precio inicial. Puedes registrarlo "
                                "desde el módulo Precios; no vuelvas a crear el producto."
                            )

                    if initial_price is not None and initial_price_saved:
                        st.success("Producto y precio inicial registrados correctamente.")
                    elif initial_price is None:
                        st.success("Producto creado correctamente.")
                except ValueError as error:
                    st.error(str(error))
                except Exception:
                    st.error(
                        "No se pudo crear el producto. Comprueba que el SKU "
                        "y el código de barras no estén duplicados en esa sucursal."
                    )

    if not readable_ids:
        st.info("Tu rol no tiene permiso para consultar el catálogo de productos.")
        return

    try:
        products = fetch_all_pages(
            supabase.table("products")
            .select(PRODUCT_COLUMNS)
            .in_("supermarket_id", readable_ids)
            .order("name"),
            page_size=1000,
        )
    except Exception:
        st.error("No se pudo cargar el catálogo de productos.")
        return

    if not products:
        st.info("Todavía no hay productos registrados en las sucursales seleccionadas.")
        return

    branch_names = {
        int(branch["id"]): str(branch.get("name") or f"Sucursal {branch['id']}")
        for branch in selected_branches
        if branch.get("id") is not None
    }
    active_only = st.toggle(
        "Mostrar solamente productos activos",
        value=True,
        key="pri_products_active_only",
    )
    search_text = st.text_input(
        "Buscar productos",
        placeholder="Nombre, SKU, código de barras o marca",
        key="pri_products_search",
    ).strip().casefold()

    categories = sorted({
        str(item.get("category")).strip()
        for item in products if item.get("category")
    }, key=str.casefold)
    brands = sorted({
        str(item.get("brand")).strip()
        for item in products if item.get("brand")
    }, key=str.casefold)
    units = sorted({
        str(item.get("unit")).strip()
        for item in products if item.get("unit")
    }, key=str.casefold)

    filter_cols = st.columns(3)
    with filter_cols[0]:
        category_filter = st.selectbox("Categoría", ["Todas"] + categories)
    with filter_cols[1]:
        brand_filter = st.selectbox("Marca", ["Todas"] + brands)
    with filter_cols[2]:
        unit_filter = st.selectbox("Unidad", ["Todas"] + units)

    filtered_products = []
    for item in products:
        if active_only and item.get("is_active") is not True:
            continue
        if category_filter != "Todas" and item.get("category") != category_filter:
            continue
        if brand_filter != "Todas" and item.get("brand") != brand_filter:
            continue
        if unit_filter != "Todas" and item.get("unit") != unit_filter:
            continue
        searchable = " ".join(str(item.get(field) or "") for field in (
            "name", "sku", "barcode", "brand", "category"
        )).casefold()
        if search_text and search_text not in searchable:
            continue
        filtered_products.append(item)

    total = len(filtered_products)
    st.caption(f"{total:,} productos coinciden con los filtros.")
    if not filtered_products:
        st.info("No hay productos que coincidan con la búsqueda y los filtros.")
        return

    controls = st.columns([1, 2])
    with controls[0]:
        page_size = st.selectbox(
            "Productos por página",
            options=list(PAGE_SIZES),
            index=0,
            key="pri_products_page_size",
        )
    page_count = max(1, (total + page_size - 1) // page_size)
    with controls[1]:
        page_number = st.selectbox(
            "Página",
            options=list(range(1, page_count + 1)),
            format_func=lambda value: f"{value} de {page_count}",
            key="pri_products_page_number",
        )
    start = (page_number - 1) * page_size
    page_products = filtered_products[start:start + page_size]
    st.caption(f"Mostrando {start + 1:,}–{start + len(page_products):,} de {total:,}")

    latest_prices: dict[tuple[int, int], Any] = {}
    prices_loaded = True
    if price_readable_ids:
        try:
            price_records = fetch_all_pages(
                supabase.table("price_history")
                .select("supermarket_id, product_id, price, recorded_at")
                .in_("supermarket_id", price_readable_ids)
                .in_("product_id", [int(item["id"]) for item in page_products])
                .order("recorded_at", desc=True),
                page_size=1000,
            )
            latest_prices = latest_price_map(price_records)
        except Exception:
            prices_loaded = False
            st.warning(
                "El catálogo se cargó, pero no fue posible consultar los precios. "
                "Revisa el módulo Precios."
            )

    display_rows = []
    for product in page_products:
        branch_id = int(product["supermarket_id"])
        product_id = int(product["id"])
        if branch_id not in price_readable_ids:
            price_label = "Sin acceso"
        elif not prices_loaded:
            price_label = "No disponible"
        else:
            price = latest_prices.get((branch_id, product_id))
            price_label = _format_price(price) if price is not None else "Sin precio"
        display_rows.append({
            "Producto": product.get("name"),
            "SKU": product.get("sku") or "—",
            "Código de barras": product.get("barcode") or "—",
            "Marca": product.get("brand") or "—",
            "Categoría": product.get("category") or "—",
            "Unidad": product.get("unit") or "—",
            "Precio de venta (USD)": price_label,
            "Sucursal": branch_names.get(branch_id, f"Sucursal {branch_id}"),
            "Estado": "Activo" if product.get("is_active") else "Inactivo",
        })
    st.dataframe(display_rows, use_container_width=True, hide_index=True)

    _render_bulk_editor(supabase, principal, page_products, branch_names)

    manageable = [
        item for item in page_products
        if _can(principal, "products.update", int(item["supermarket_id"]))
        or _can(principal, "products.delete", int(item["supermarket_id"]))
    ]
    if manageable:
        st.divider()
        st.markdown("**Administración individual**")
        label_to_product = {
            (
                f"{item.get('name') or 'Producto'} · "
                f"{item.get('sku') or 'Sin SKU'} · #{int(item['id'])}"
            ): item
            for item in manageable
        }
        selected_label = st.selectbox(
            "Selecciona un producto para administrarlo",
            options=list(label_to_product),
            key="pri_products_single_editor",
        )
        _show_product_editor(supabase, principal, label_to_product[selected_label])
