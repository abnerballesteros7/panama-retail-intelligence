"""PRI FoodTrace workspace for lot-level dairy traceability.

All writes use the authenticated Supabase client or public SECURITY INVOKER RPC
adapters backed by private transactional implementations. PostgreSQL RLS and
the FoodTrace entitlement remain the authorization boundary.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd
import streamlit as st

from src.db_pagination import fetch_all_pages


QUALITY_LABELS = {
    "pending": "Pendiente",
    "released": "Liberado",
    "quarantined": "En cuarentena",
    "rejected": "Rechazado",
}
ITEM_TYPES = {
    "raw_material": "Materia prima",
    "ingredient": "Ingrediente",
    "packaging": "Empaque",
    "work_in_process": "Producto en proceso",
    "finished_good": "Producto terminado",
}


def parse_consumption_lines(raw: str) -> list[dict[str, Any]]:
    """Parse one lot_id=quantity pair per line without accepting ambiguous values."""
    result: list[dict[str, Any]] = []
    seen: set[int] = set()
    for line_number, line in enumerate(str(raw or "").splitlines(), start=1):
        value = line.strip()
        if not value:
            continue
        if "=" not in value:
            raise ValueError(f"Línea {line_number}: usa el formato ID_LOTE=CANTIDAD.")
        lot_text, quantity_text = value.split("=", 1)
        try:
            lot_id = int(lot_text.strip())
            quantity = Decimal(quantity_text.strip().replace(",", "."))
        except (ValueError, InvalidOperation):
            raise ValueError(f"Línea {line_number}: lote o cantidad no válidos.") from None
        if lot_id <= 0 or not quantity.is_finite() or quantity <= 0:
            raise ValueError(f"Línea {line_number}: el lote y la cantidad deben ser positivos.")
        if lot_id in seen:
            raise ValueError(f"Línea {line_number}: no repitas el mismo ID de lote.")
        seen.add(lot_id)
        result.append({"lot_id": lot_id, "quantity": str(quantity)})
    if not result:
        raise ValueError("Registra al menos un lote de entrada.")
    return result


def _load_rows(supabase, table: str, columns: str, organization_id: int, branch_id: int | None = None) -> list[dict]:
    query = supabase.table(table).select(columns).eq("organization_id", organization_id)
    if branch_id is not None:
        query = query.eq("branch_id", branch_id)
    return fetch_all_pages(query, page_size=1000)


def _options(rows: list[dict], name_key: str, extra_key: str | None = None) -> dict[str, dict]:
    result = {}
    for row in rows:
        name = str(row.get(name_key) or "Registro")
        if extra_key and row.get(extra_key):
            name += f" · {row[extra_key]}"
        result[f"{name} · #{row['id']}"] = row
    return result


def _rpc(supabase, name: str, params: dict) -> Any:
    response = supabase.rpc(name, params).execute()
    return response.data


def render_foodtrace_page(supabase, principal: dict, selected_branches: list[dict]) -> None:
    """Render FoodTrace operations for the authorized branch scope."""
    # Initialize before any branch or data-loading path; Streamlit reruns this function.
    active_items: list[dict] = []
    st.subheader("PRI FoodTrace")
    st.caption(
        "Trazabilidad de materias primas, producción, lotes terminados y despachos. "
        "Los saldos se calculan desde movimientos registrados; no se editan manualmente."
    )
    branches = [
        row for row in selected_branches
        if isinstance(row, dict) and row.get("id") is not None
        and row.get("organization_id") is not None
    ]
    if not branches:
        st.info("No hay sucursales autorizadas para FoodTrace.")
        return
    labels = {
        f"{row.get('name') or 'Sucursal'} · #{row['id']}": row
        for row in branches
    }
    selected_label = st.selectbox("Sucursal de operación", list(labels), key="pri_foodtrace_branch")
    branch = labels[selected_label]
    organization_id = int(branch["organization_id"])
    branch_id = int(branch["id"])
    can_manage = any(
        item.get("organization_id") == organization_id
        and item.get("role_slug") in {"owner", "manager"}
        for item in principal.get("organization_roles", [])
        if isinstance(item, dict)
    )

    try:
        items = _load_rows(supabase, "foodtrace_items", "id,item_code,name,item_type,base_unit,is_active", organization_id)
        shelf_life_rules = _load_rows(supabase, "foodtrace_shelf_life_rules", "id,item_id,shelf_life_days,calculation_basis,effective_from,effective_to,approval_reference,approved_at,is_active", organization_id)
        shelf_life_rule_events = _load_rows(supabase, "foodtrace_shelf_life_rule_events", "id,rule_id,event_type,previous_effective_to,new_effective_to,event_reason,actor_user_id,created_at", organization_id)
        suppliers = _load_rows(supabase, "foodtrace_suppliers", "id,supplier_code,name,is_active", organization_id)
        customers = _load_rows(supabase, "foodtrace_customers", "id,customer_code,name,is_active", organization_id)
        lots = _load_rows(supabase, "foodtrace_lots", "id,branch_id,item_id,lot_code,supplier_id,supplier_lot_code,lot_origin,production_date,expiry_date,quality_status,created_at", organization_id, branch_id)
        movements = _load_rows(supabase, "foodtrace_lot_movements", "id,lot_id,movement_type,quantity_delta,reason,reference_type,reference_id,created_at", organization_id, branch_id)
        recipes = _load_rows(supabase, "foodtrace_recipes", "id,recipe_code,name,output_item_id,version,effective_from,is_active", organization_id)
        recipe_lines = _load_rows(supabase, "foodtrace_recipe_lines", "id,recipe_id,input_item_id,quantity_per_output", organization_id)
        quality_events = _load_rows(supabase, "foodtrace_quality_events", "id,lot_id,previous_status,new_status,reason,actor_user_id,created_at", organization_id)
        storage_observations = _load_rows(supabase, "foodtrace_storage_observations", "id,branch_id,location_label,observation_type,observed_value,unit,observation,corrective_action,observed_at,recorded_by", organization_id, branch_id)
    except Exception:
        st.error("No se pudo consultar FoodTrace. Verifica que la migración esté instalada y que tu organización tenga el módulo habilitado.")
        return

    # Shared by the catalog, BOM, receipt, and production forms.
    active_items = [row for row in items if row.get("is_active")]
    item_by_id = {int(row["id"]): row for row in items}
    shelf_life_rule_by_id = {int(row["id"]): row for row in shelf_life_rules}
    active_shelf_life_by_item = {}
    today_iso = date.today().isoformat()
    for rule in sorted(
        shelf_life_rules,
        key=lambda row: (str(row.get("effective_from") or ""), int(row["id"])),
        reverse=True,
    ):
        if not rule.get("is_active"):
            continue
        if str(rule.get("effective_from") or "1900-01-01") > today_iso:
            continue
        if rule.get("effective_to") and str(rule["effective_to"]) < today_iso:
            continue
        active_shelf_life_by_item.setdefault(int(rule["item_id"]), rule)
    supplier_by_id = {int(row["id"]): row for row in suppliers}
    customer_by_id = {int(row["id"]): row for row in customers}
    balance_by_lot: dict[int, Decimal] = defaultdict(Decimal)
    for movement in movements:
        balance_by_lot[int(movement["lot_id"])] += Decimal(str(movement.get("quantity_delta") or 0))

    active_lots = sum(value > 0 for value in balance_by_lot.values())
    expired_lots = sum(
        bool(row.get("expiry_date"))
        and str(row["expiry_date"]) < date.today().isoformat()
        and balance_by_lot[int(row["id"])] > 0
        for row in lots
    )
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Lotes registrados", f"{len(lots):,}")
    k2.metric("Lotes con saldo", f"{active_lots:,}")
    k3.metric("Movimientos registrados", f"{len(movements):,}")
    k4.metric("Lotes vencidos con saldo", f"{expired_lots:,}")

    st.markdown("#### Inventario por lote")
    if lots:
        st.dataframe(pd.DataFrame([
            {
                "ID lote": row["id"],
                "Producto": item_by_id.get(int(row["item_id"]), {}).get("name", "—"),
                "Código de lote": row["lot_code"],
                "Origen": "Producción" if row["lot_origin"] == "production" else "Recepción",
                "Vencimiento": row.get("expiry_date") or "No configurado",
                "Calidad": QUALITY_LABELS.get(row["quality_status"], row["quality_status"]),
                "Saldo": str(balance_by_lot[int(row["id"])]),
            }
            for row in sorted(lots, key=lambda item: (item.get("expiry_date") or "9999-12-31", int(item["id"])))
        ]), use_container_width=True, hide_index=True)
    else:
        st.info("No hay lotes registrados en esta sucursal.")

    tab_catalog, tab_receipt, tab_production, tab_dispatch, tab_quality, tab_storage, tab_trace = st.tabs([
        "Maestros", "Recepción", "Producción", "Despachos", "Calidad", "Condiciones", "Trazabilidad"
    ])

    with tab_catalog:
        st.markdown("#### Catálogo operativo")
        if items:
            st.dataframe(pd.DataFrame([
                {"Código": row["item_code"], "Producto / insumo": row["name"],
                 "Tipo": ITEM_TYPES.get(row["item_type"], row["item_type"]),
                 "Unidad base": row["base_unit"], "Activo": row["is_active"]}
                for row in items
            ]), use_container_width=True, hide_index=True)
        else:
            st.info("Todavía no hay productos o materias primas configurados.")
        if can_manage:
            with st.expander("Registrar producto o insumo", expanded=False):
                with st.form("pri_foodtrace_new_item"):
                    code = st.text_input("Código interno", max_chars=80)
                    name = st.text_input("Nombre", max_chars=180)
                    item_type = st.selectbox("Clasificación", list(ITEM_TYPES), format_func=lambda x: ITEM_TYPES[x])
                    unit = st.text_input("Unidad base (ej. kg, L, unidad)", max_chars=24)
                    submit = st.form_submit_button("Guardar en catálogo")
                if submit:
                    try:
                        supabase.table("foodtrace_items").insert({
                            "organization_id": organization_id, "item_code": code.strip(),
                            "name": name.strip(), "item_type": item_type, "base_unit": unit.strip()
                        }).execute()
                        st.success("Producto registrado.")
                        st.rerun()
                    except Exception:
                        st.error("No se pudo guardar. Comprueba que el código no esté duplicado y que los campos estén completos.")
            with st.expander("Recetas y fórmulas (BOM)", expanded=False):
                output_items = [row for row in active_items if row.get("item_type") in {"work_in_process","finished_good"}]
                input_items = [row for row in active_items if row.get("item_type") in {"raw_material","ingredient","packaging"}]
                if output_items:
                    with st.form("pri_foodtrace_new_recipe"):
                        recipe_code = st.text_input("Código de receta")
                        recipe_name = st.text_input("Nombre de receta")
                        output_options = _options(output_items, "name", "item_code")
                        output_label = st.selectbox("Producto resultante", list(output_options))
                        effective_from = st.date_input("Vigente desde", value=date.today())
                        recipe_submit = st.form_submit_button("Crear versión de receta")
                    if recipe_submit:
                        try:
                            supabase.table("foodtrace_recipes").insert({
                                "organization_id": organization_id, "recipe_code": recipe_code.strip(),
                                "name": recipe_name.strip(), "output_item_id": int(output_options[output_label]["id"]),
                                "version": 1, "effective_from": effective_from.isoformat()
                            }).execute()
                            st.success("Versión de receta creada.")
                            st.rerun()
                        except Exception:
                            st.error("No se pudo crear la receta. Verifica el código y el producto de salida.")
                else:
                    st.info("Registra primero un producto en proceso o terminado.")
                if recipes and input_items:
                    recipe_options = _options(recipes, "name", "recipe_code")
                    input_options = _options(input_items, "name", "item_code")
                    with st.form("pri_foodtrace_recipe_line"):
                        recipe_label = st.selectbox("Receta", list(recipe_options))
                        input_label = st.selectbox("Insumo", list(input_options))
                        per_output = st.number_input("Cantidad por unidad de salida", min_value=0.000001, value=1.0, format="%.6f")
                        line_submit = st.form_submit_button("Añadir insumo a la receta")
                    if line_submit:
                        try:
                            supabase.table("foodtrace_recipe_lines").insert({
                                "organization_id": organization_id,
                                "recipe_id": int(recipe_options[recipe_label]["id"]),
                                "input_item_id": int(input_options[input_label]["id"]),
                                "quantity_per_output": per_output
                            }).execute()
                            st.success("Insumo añadido a la fórmula.")
                            st.rerun()
                        except Exception:
                            st.error("No se pudo añadir el insumo. No repitas un insumo en la misma versión de receta.")
                if recipes:
                    st.dataframe(pd.DataFrame([
                        {"Código": row["recipe_code"], "Receta": row["name"],
                         "Versión": row["version"],
                         "Producto de salida": item_by_id.get(int(row["output_item_id"]), {}).get("name", "—"),
                         "Vigente desde": row["effective_from"]}
                        for row in recipes
                    ]), use_container_width=True, hide_index=True)
            with st.expander("Registrar proveedor o cliente", expanded=False):
                left, right = st.columns(2)
                with left:
                    with st.form("pri_foodtrace_new_supplier"):
                        supplier_code = st.text_input("Código de proveedor")
                        supplier_name = st.text_input("Nombre del proveedor")
                        supplier_submit = st.form_submit_button("Guardar proveedor")
                    if supplier_submit:
                        try:
                            supabase.table("foodtrace_suppliers").insert({
                                "organization_id": organization_id, "supplier_code": supplier_code.strip(),
                                "name": supplier_name.strip()
                            }).execute()
                            st.success("Proveedor registrado.")
                            st.rerun()
                        except Exception:
                            st.error("No se pudo guardar el proveedor.")
                with right:
                    with st.form("pri_foodtrace_new_customer"):
                        customer_code = st.text_input("Código de cliente")
                        customer_name = st.text_input("Nombre del cliente")
                        customer_submit = st.form_submit_button("Guardar cliente")
                    if customer_submit:
                        try:
                            supabase.table("foodtrace_customers").insert({
                                "organization_id": organization_id, "customer_code": customer_code.strip(),
                                "name": customer_name.strip()
                            }).execute()
                            st.success("Cliente registrado.")
                            st.rerun()
                        except Exception:
                            st.error("No se pudo guardar el cliente.")
        else:
            st.caption("El catálogo es de consulta. Las altas están reservadas al Owner y Manager.")

    with tab_receipt:
        st.markdown("#### Recepción de materias primas")
        active_suppliers = [row for row in suppliers if row.get("is_active")]
        if not can_manage:
            st.info("Solo Owner o Manager puede registrar recepciones.")
        elif not active_items:
            st.info("Primero registra los productos y materias primas en el catálogo.")
        else:
            item_opts = _options(active_items, "name", "item_code")
            supplier_opts = {"Sin proveedor asociado": None, **_options(active_suppliers, "name", "supplier_code")}
            with st.form("pri_foodtrace_receipt_form"):
                item_label = st.selectbox("Materia prima / producto", list(item_opts))
                supplier_label = st.selectbox("Proveedor", list(supplier_opts))
                lot_code = st.text_input("Código de lote interno", max_chars=100)
                supplier_lot = st.text_input("Lote del proveedor (opcional)", max_chars=100)
                quantity = st.number_input("Cantidad recibida", min_value=0.000001, value=1.0, format="%.6f")
                receipt_rule = active_shelf_life_by_item.get(int(item_opts[item_label]["id"]))
                receipt_expiry_suggestion = None
                if receipt_rule and receipt_rule["calculation_basis"] == "receipt_date":
                    receipt_expiry_suggestion = date.today() + timedelta(days=int(receipt_rule["shelf_life_days"]))
                    st.caption(
                        f"Regla aprobada: {receipt_rule['shelf_life_days']} días desde recepción. "
                        f"Sugerencia {receipt_expiry_suggestion.isoformat()}; confirma contra etiqueta y calidad."
                    )
                elif receipt_rule:
                    st.caption("La regla aprobada se calcula desde producción; registra el vencimiento indicado por el proveedor.")
                else:
                    st.caption("No hay regla de vida útil aprobada para este artículo. Usa la fecha documentada por el proveedor.")
                expiry = st.date_input("Fecha de vencimiento (si aplica)", value=receipt_expiry_suggestion)
                quality = st.selectbox("Estado inicial de calidad", ["pending", "quarantined"], format_func=lambda x: QUALITY_LABELS[x])
                reason = st.text_input("Motivo / documento de recepción", value="Recepción de proveedor", max_chars=500)
                submit = st.form_submit_button("Registrar recepción")
            if submit:
                try:
                    supplier = supplier_opts[supplier_label]
                    lot_id = _rpc(supabase, "foodtrace_post_receipt", {
                        "p_organization_id": organization_id, "p_branch_id": branch_id,
                        "p_item_id": int(item_opts[item_label]["id"]), "p_lot_code": lot_code.strip(),
                        "p_quantity": quantity, "p_supplier_id": int(supplier["id"]) if supplier else None,
                        "p_supplier_lot_code": supplier_lot.strip() or None,
                        "p_expiry_date": expiry.isoformat() if expiry else None,
                        "p_quality_status": quality, "p_reason": reason.strip()
                    })
                    st.success(f"Recepción registrada. Lote interno #{lot_id}.")
                    st.rerun()
                except Exception:
                    st.error("No se pudo registrar la recepción. Revisa el lote, la cantidad, el proveedor y los permisos.")

    with tab_production:
        st.markdown("#### Orden de producción")
        if not can_manage:
            st.info("Solo Owner o Manager puede registrar producción.")
        else:
            released_lots = sorted(
                [
                    row for row in lots
                    if row.get("quality_status") == "released"
                    and balance_by_lot[int(row["id"])] > 0
                    and (not row.get("expiry_date") or str(row["expiry_date"]) >= date.today().isoformat())
                ],
                key=lambda row: (row.get("expiry_date") or "9999-12-31", int(row["id"])),
            )
            output_items = [row for row in items if row.get("is_active") and row.get("item_type") in {"work_in_process","finished_good"}]
            if not released_lots or not output_items:
                st.info("Se requieren lotes de entrada liberados y un producto de salida configurado.")
            else:
                st.markdown("**Lotes de insumo disponibles · orden FEFO**")
                st.dataframe(pd.DataFrame([
                    {"ID_LOTE": row["id"], "Lote": row["lot_code"],
                     "Insumo": item_by_id.get(int(row["item_id"]), {}).get("name", "—"),
                     "Vencimiento": row.get("expiry_date") or "Sin fecha configurada",
                     "Saldo": str(balance_by_lot[int(row["id"])])}
                    for row in released_lots
                ]), use_container_width=True, hide_index=True)
                lot_options = _options(released_lots, "lot_code")
                output_options = _options(output_items, "name", "item_code")
                st.caption("En consumos escribe un lote por línea con el formato ID_LOTE=CANTIDAD. El ID aparece en la tabla de lotes.")
                with st.form("pri_foodtrace_production_form"):
                    order_code = st.text_input("Código de orden")
                    recipe_choices = {"Producción sin receta": None, **_options([row for row in recipes if row.get("is_active")], "name", "recipe_code")}
                    recipe_label = st.selectbox("Fórmula / receta (opcional)", list(recipe_choices))
                    output_item_label = st.selectbox("Producto resultante", list(output_options))
                    output_lot_code = st.text_input("Código del lote terminado")
                    actual_output = st.number_input("Cantidad producida", min_value=0.000001, value=1.0, format="%.6f")
                    waste = st.number_input("Merma / desperdicio", min_value=0.0, value=0.0, format="%.6f")
                    production_date = st.date_input("Fecha de producción", value=date.today())
                    output_item_id = int(output_options[output_item_label]["id"])
                    applicable_production_rules = sorted(
                        [
                            rule for rule in shelf_life_rules
                            if int(rule["item_id"]) == output_item_id
                            and rule.get("is_active")
                            and str(rule.get("effective_from") or "1900-01-01") <= production_date.isoformat()
                            and (
                                not rule.get("effective_to")
                                or str(rule["effective_to"]) >= production_date.isoformat()
                            )
                        ],
                        key=lambda rule: (str(rule.get("effective_from") or ""), int(rule["id"])),
                        reverse=True,
                    )
                    production_rule = applicable_production_rules[0] if applicable_production_rules else None
                    production_expiry_suggestion = None
                    if production_rule and production_rule["calculation_basis"] == "production_date":
                        production_expiry_suggestion = production_date + timedelta(days=int(production_rule["shelf_life_days"]))
                        st.caption(
                            f"Regla aprobada: {production_rule['shelf_life_days']} días desde producción. "
                            f"Sugerencia {production_expiry_suggestion.isoformat()}; confirma con calidad antes de registrar."
                        )
                    elif production_rule:
                        st.caption("La regla activa se calcula desde recepción, no desde producción. Introduce la fecha aprobada para el producto terminado.")
                    else:
                        st.caption("No hay regla de vida útil aprobada para este producto. PRI no infiere vencimientos.")
                    expiry = st.date_input(
                        "Vencimiento del lote terminado",
                        value=production_expiry_suggestion,
                        key="pri_foodtrace_prod_expiry",
                    )
                    input_lines = st.text_area("Lotes consumidos (ID_LOTE=CANTIDAD)", placeholder="123=25.5\n124=3")
                    notes = st.text_area("Observaciones (opcional)")
                    submit = st.form_submit_button("Registrar producción")
                if submit:
                    try:
                        inputs = parse_consumption_lines(input_lines)
                        allowed_lot_ids = {int(row["id"]) for row in released_lots}
                        if any(int(row["lot_id"]) not in allowed_lot_ids for row in inputs):
                            raise ValueError("Solo puedes consumir lotes liberados y con saldo en esta sucursal.")
                        result = _rpc(supabase, "foodtrace_post_production", {
                            "p_organization_id": organization_id, "p_branch_id": branch_id,
                            "p_order_code": order_code.strip(),
                            "p_output_item_id": int(output_options[output_item_label]["id"]),
                            "p_output_lot_code": output_lot_code.strip(),
                            "p_actual_output": actual_output, "p_waste": waste,
                            "p_production_date": production_date.isoformat(),
                            "p_expiry_date": expiry.isoformat() if expiry else None,
                            "p_inputs": inputs,
                            "p_recipe_id": int(recipe_choices[recipe_label]["id"]) if recipe_choices[recipe_label] else None,
                            "p_notes": notes.strip() or None
                        })
                        st.success(f"Orden de producción #{result} registrada con sus consumos y lote de salida.")
                        st.rerun()
                    except ValueError as error:
                        st.error(str(error))
                    except Exception as error:
                        message = str(error)
                        st.error(message if "FEFO" in message or "receta" in message.lower() else "No se pudo registrar la producción. La operación se revierte completa si un lote no tiene saldo o no está liberado.")

    with tab_dispatch:
        st.markdown("#### Despacho y distribución")
        if not can_manage:
            st.info("Solo Owner o Manager puede registrar despachos.")
        else:
            available_lots = sorted(
                [
                    row for row in lots
                    if row.get("quality_status") == "released"
                    and balance_by_lot[int(row["id"])] > 0
                    and (not row.get("expiry_date") or str(row["expiry_date"]) >= date.today().isoformat())
                ],
                key=lambda row: (row.get("expiry_date") or "9999-12-31", int(row["id"])),
            )
            active_customers = [row for row in customers if row.get("is_active")]
            if not available_lots or not active_customers:
                st.info("Se requieren lotes liberados con saldo y clientes configurados.")
            else:
                lot_opts = _options(available_lots, "lot_code")
                customer_opts = _options(active_customers, "name", "customer_code")
                with st.form("pri_foodtrace_dispatch_form"):
                    dispatch_code = st.text_input("Número de despacho")
                    lot_label = st.selectbox("Lote a despachar", list(lot_opts))
                    customer_label = st.selectbox("Cliente / destino", list(customer_opts))
                    dispatch_balance = balance_by_lot[int(lot_opts[lot_label]["id"])]
                    dispatch_balance_text = f"{dispatch_balance:,.6f}".rstrip("0").rstrip(".")
                    st.caption("Saldo disponible: " + dispatch_balance_text)
                    quantity = st.number_input("Cantidad", min_value=0.000001, value=1.0, format="%.6f")
                    document = st.text_input("Documento de despacho (opcional)")
                    submit = st.form_submit_button("Registrar despacho")
                if submit:
                    try:
                        result = _rpc(supabase, "foodtrace_post_dispatch", {
                            "p_organization_id": organization_id, "p_branch_id": branch_id,
                            "p_customer_id": int(customer_opts[customer_label]["id"]),
                            "p_lot_id": int(lot_opts[lot_label]["id"]),
                            "p_dispatch_code": dispatch_code.strip(), "p_quantity": quantity,
                            "p_document_reference": document.strip() or None
                        })
                        st.success(f"Despacho #{result} registrado.")
                        st.rerun()
                    except Exception as error:
                        message = str(error)
                        st.error(message if "FEFO" in message else "No se pudo registrar. El sistema bloquea lotes vencidos, no liberados o con saldo insuficiente.")

    with tab_quality:
        st.markdown("#### Liberación y control de calidad")
        if not can_manage:
            st.info("Solo Owner o Manager puede cambiar estados y reglas de calidad.")
        elif lots:
            lot_opts = _options(lots, "lot_code")
            with st.form("pri_foodtrace_quality_form"):
                lot_label = st.selectbox("Lote", list(lot_opts))
                status = st.selectbox("Nuevo estado", ["pending", "released", "quarantined", "rejected"], format_func=lambda x: QUALITY_LABELS[x])
                reason = st.text_input("Motivo / evidencia de revisión", max_chars=500)
                submit = st.form_submit_button("Guardar decisión de calidad")
            if submit:
                try:
                    _rpc(supabase, "foodtrace_set_lot_quality_status", {
                        "p_organization_id": organization_id, "p_branch_id": branch_id,
                        "p_lot_id": int(lot_opts[lot_label]["id"]),
                        "p_new_status": status, "p_reason": reason.strip()
                    })
                    st.success("Estado de calidad actualizado y auditado.")
                    st.rerun()
                except Exception:
                    st.error("No se pudo actualizar el estado. Registra un motivo y verifica los permisos.")
        else:
            st.info("No hay lotes para revisar.")

        st.divider()
        st.markdown("#### Reglas de vida útil aprobadas")
        if shelf_life_rules:
            st.dataframe(pd.DataFrame([
                {
                    "Artículo": item_by_id.get(int(row["item_id"]), {}).get("name", "—"),
                    "Vida útil (días)": row["shelf_life_days"],
                    "Base de cálculo": "Producción" if row["calculation_basis"] == "production_date" else "Recepción",
                    "Vigente desde": row["effective_from"],
                    "Vigente hasta": row.get("effective_to") or "Sin fecha final",
                    "Referencia aprobada": row["approval_reference"],
                    "Aprobada": row["approved_at"],
                    "Activa": row["is_active"],
                }
                for row in sorted(shelf_life_rules, key=lambda item: (str(item.get("effective_from") or ""), int(item["id"])), reverse=True)
            ]), use_container_width=True, hide_index=True)
        else:
            st.info("No hay reglas de vida útil configuradas. PRI no asigna días ni límites por defecto.")

        if can_manage:
            eligible_items = [row for row in items if row.get("is_active")]
            if eligible_items:
                with st.expander("Registrar regla aprobada por calidad", expanded=False):
                    item_rule_options = _options(eligible_items, "name", "item_code")
                    with st.form("pri_foodtrace_shelf_life_rule_form"):
                        rule_item_label = st.selectbox("Artículo", list(item_rule_options))
                        selected_rule_item = item_rule_options[rule_item_label]
                        shelf_life_days = st.number_input("Vida útil aprobada (días)", min_value=1, max_value=3650, value=1, step=1)
                        expected_basis = (
                            "production_date"
                            if selected_rule_item.get("item_type") in {"work_in_process", "finished_good"}
                            else "receipt_date"
                        )
                        calculation_basis = st.selectbox(
                            "Base de cálculo",
                            [expected_basis],
                            format_func=lambda value: "Desde producción" if value == "production_date" else "Desde recepción",
                            disabled=True,
                        )
                        st.caption(
                            "La base se determina según la clasificación del artículo: "
                            "los insumos recibidos se calculan desde recepción y los productos fabricados desde producción."
                        )
                        effective_from = st.date_input("Vigente desde", value=date.today())
                        effective_to = st.date_input("Vigente hasta (opcional)", value=None)
                        approval_reference = st.text_input("Referencia / documento de aprobación", max_chars=500)
                        save_rule = st.form_submit_button("Guardar regla de calidad")
                    if save_rule:
                        try:
                            supabase.table("foodtrace_shelf_life_rules").insert({
                                "organization_id": organization_id,
                                "item_id": int(item_rule_options[rule_item_label]["id"]),
                                "shelf_life_days": int(shelf_life_days),
                                "calculation_basis": calculation_basis,
                                "effective_from": effective_from.isoformat(),
                                "effective_to": effective_to.isoformat() if effective_to else None,
                                "approval_reference": approval_reference.strip(),
                            }).execute()
                            st.success("Regla de vida útil guardada con responsable y fecha de aprobación.")
                            st.rerun()
                        except Exception:
                            st.error("No se pudo guardar. Verifica la referencia y desactiva otra regla abierta del mismo artículo si existe.")

            active_rules_to_close = [
                row for row in shelf_life_rules if row.get("is_active")
            ]
            if active_rules_to_close:
                rule_options = {
                    f"{item_by_id.get(int(row['item_id']), {}).get('name', 'Artículo')} · {row['shelf_life_days']} días · #{row['id']}": row
                    for row in active_rules_to_close
                }
                with st.expander("Cerrar vigencia de una regla", expanded=False):
                    with st.form("pri_foodtrace_close_shelf_life_rule"):
                        rule_label = st.selectbox("Regla activa", list(rule_options))
                        effective_to = st.date_input("Último día de vigencia", value=date.today())
                        change_reason = st.text_input("Motivo del cambio", max_chars=500)
                        close_rule = st.form_submit_button("Cerrar vigencia")
                    if close_rule:
                        try:
                            supabase.table("foodtrace_shelf_life_rules").update({
                                "effective_to": effective_to.isoformat(),
                                "last_change_reason": change_reason.strip(),
                            }).eq("organization_id", organization_id).eq(
                                "id", int(rule_options[rule_label]["id"])
                            ).execute()
                            st.success("Vigencia cerrada. La regla y su historial de aprobación permanecen registrados.")
                            st.rerun()
                        except Exception:
                            st.error("No se pudo cerrar la vigencia. Verifica que no se solape con otra regla activa.")
        else:
            st.caption("La administración de reglas queda reservada al Owner y Manager.")

        st.markdown("#### Historial de reglas de vida útil")
        if shelf_life_rule_events:
            st.dataframe(pd.DataFrame([
                {
                    "Artículo": item_by_id.get(
                        int(shelf_life_rule_by_id.get(int(event["rule_id"]), {}).get("item_id", 0)),
                        {},
                    ).get("name", "—"),
                    "Evento": {
                        "created": "Regla creada",
                        "validity_closed": "Vigencia cerrada",
                        "validity_reopened": "Vigencia reabierta",
                    }.get(event["event_type"], event["event_type"]),
                    "Vigencia anterior": event.get("previous_effective_to") or "—",
                    "Nueva vigencia": event.get("new_effective_to") or "Sin fecha final",
                    "Motivo / referencia": event.get("event_reason") or "—",
                    "Usuario": str(event.get("actor_user_id") or "—")[:8],
                    "Fecha": event["created_at"],
                }
                for event in sorted(shelf_life_rule_events, key=lambda row: str(row["created_at"]), reverse=True)
            ]), use_container_width=True, hide_index=True)
        else:
            st.info("Todavía no hay eventos de reglas de vida útil.")

    with tab_storage:
        st.markdown("#### Observaciones de almacenamiento")
        st.caption("Registro manual de condiciones observadas. PRI no simula sensores ni inventa lecturas; los límites aceptables deben ser definidos por el responsable de calidad.")
        if storage_observations:
            st.dataframe(pd.DataFrame([
                {"Fecha y hora": row["observed_at"], "Ubicación": row["location_label"],
                 "Tipo": "Temperatura" if row["observation_type"] == "temperature" else "Condición",
                 "Valor": f'{row["observed_value"]} {row["unit"]}' if row["observation_type"] == "temperature" else row.get("observation"),
                 "Acción correctiva": row.get("corrective_action") or "—"}
                for row in storage_observations
            ]), use_container_width=True, hide_index=True)
        else:
            st.info("Todavía no hay observaciones registradas.")
        if can_manage:
            with st.form("pri_foodtrace_storage_observation"):
                location = st.text_input("Ubicación / cámara / área", max_chars=120)
                observation_type = st.selectbox("Tipo de observación", ["temperature", "condition"], format_func=lambda x: "Temperatura" if x == "temperature" else "Condición")
                if observation_type == "temperature":
                    observed_value = st.number_input("Temperatura observada", value=0.0, format="%.2f")
                    unit = st.selectbox("Unidad", ["°C", "°F"])
                    observation = None
                else:
                    observed_value = None
                    unit = None
                    observation = st.text_input("Condición observada", max_chars=500)
                corrective_action = st.text_area("Acción correctiva (si aplica)", max_chars=1000)
                submit = st.form_submit_button("Registrar observación")
            if submit:
                try:
                    supabase.table("foodtrace_storage_observations").insert({
                        "organization_id": organization_id, "branch_id": branch_id,
                        "location_label": location.strip(), "observation_type": observation_type,
                        "observed_value": observed_value, "unit": unit, "observation": observation,
                        "corrective_action": corrective_action.strip() or None
                    }).execute()
                    st.success("Observación registrada con usuario y fecha del sistema.")
                    st.rerun()
                except Exception:
                    st.error("No se pudo registrar la observación. Verifica la ubicación y el dato requerido.")
        else:
            st.caption("El registro de observaciones está reservado al Owner y Manager.")

    with tab_trace:
        st.markdown("#### Consulta de trazabilidad")
        if not lots:
            st.info("Todavía no hay lotes registrados.")
        else:
            lot_opts = _options(lots, "lot_code")
            selected_lot_label = st.selectbox("Selecciona un lote", list(lot_opts), key="pri_foodtrace_trace_lot")
            selected_lot = lot_opts[selected_lot_label]
            lot_id = int(selected_lot["id"])
            selected_item = item_by_id.get(int(selected_lot["item_id"]), {})
            selected_quality = QUALITY_LABELS.get(
                selected_lot["quality_status"], selected_lot["quality_status"]
            )
            selected_expiry = selected_lot.get("expiry_date")
            selected_origin = (
                "Producción" if selected_lot.get("lot_origin") == "production" else "Recepción"
            )
            selected_balance = balance_by_lot[lot_id]
            selected_unit = str(selected_item.get("base_unit") or "").strip()
            balance_text = f"{selected_balance:,.6f}".rstrip("0").rstrip(".")
            if selected_unit:
                balance_text = f"{balance_text} {selected_unit}"
            expiry_text = (
                date.fromisoformat(str(selected_expiry)[:10]).strftime("%d/%m/%Y")
                if selected_expiry else "No registrada"
            )

            with st.container(border=True):
                card_columns = st.columns([2.2, 1, 1.2])
                with card_columns[0]:
                    st.markdown(f"**{selected_item.get('name', 'Producto sin nombre')}**")
                    st.caption(
                        f"{selected_item.get('item_code', '—')} · "
                        f"Lote {selected_lot['lot_code']}"
                    )
                with card_columns[1]:
                    st.caption("Saldo disponible")
                    st.markdown(f"**{balance_text}**")
                with card_columns[2]:
                    st.caption("Calidad")
                    if selected_lot.get("quality_status") == "released":
                        st.success(selected_quality)
                    elif selected_lot.get("quality_status") == "rejected":
                        st.error(selected_quality)
                    else:
                        st.warning(selected_quality)
                st.caption(
                    f"Origen: {selected_origin}  ·  "
                    f"Vencimiento: {expiry_text}  ·  "
                    f"ID: #{lot_id}"
                )
            if not selected_expiry:
                st.info(
                    "Este lote no tiene una fecha de vencimiento registrada. "
                    "PRI no la inventa ni la calcula sin una regla aprobada aplicable."
                )
            related_movements = [row for row in movements if int(row["lot_id"]) == lot_id]
            st.markdown("**Movimientos del lote**")
            if related_movements:
                st.dataframe(pd.DataFrame([
                    {"Fecha": row["created_at"], "Tipo": row["movement_type"],
                     "Cantidad": row["quantity_delta"], "Motivo": row["reason"],
                     "Referencia": f"{row.get('reference_type') or '—'} #{row.get('reference_id') or '—'}"}
                    for row in related_movements
                ]), use_container_width=True, hide_index=True)
            lot_quality_history = [row for row in quality_events if int(row["lot_id"]) == lot_id]
            if lot_quality_history:
                st.markdown("**Historial de decisiones de calidad**")
                st.dataframe(pd.DataFrame([
                    {"Fecha": row["created_at"], "Anterior": QUALITY_LABELS.get(row["previous_status"], row["previous_status"]),
                     "Nuevo": QUALITY_LABELS.get(row["new_status"], row["new_status"]),
                     "Motivo": row["reason"]}
                    for row in lot_quality_history
                ]), use_container_width=True, hide_index=True)
            if selected_lot["lot_origin"] == "production":
                orders = _load_rows(supabase, "foodtrace_production_orders", "id,order_code,output_lot_id,actual_output_quantity,waste_quantity,production_date,created_at", organization_id, branch_id)
                order = next((row for row in orders if int(row["output_lot_id"]) == lot_id), None)
                if order:
                    st.markdown(f"**Orden de producción:** {order['order_code']}")
                    inputs = _load_rows(supabase, "foodtrace_production_inputs", "production_order_id,lot_id,quantity_consumed", organization_id)
                    related_inputs = [row for row in inputs if int(row["production_order_id"]) == int(order["id"])]
                    st.dataframe(pd.DataFrame([
                        {
                            "Lote de entrada": row["lot_id"],
                            "Código de lote": next((lot["lot_code"] for lot in lots if int(lot["id"]) == int(row["lot_id"])), "—"),
                            "Proveedor": supplier_by_id.get(
                                next((lot.get("supplier_id") for lot in lots if int(lot["id"]) == int(row["lot_id"])), None), {}
                            ).get("name", "Producción interna"),
                            "Cantidad consumida": row["quantity_consumed"],
                        }
                        for row in related_inputs
                    ]), use_container_width=True, hide_index=True)
                    dispatch_rows = _load_rows(supabase, "foodtrace_dispatches", "id,lot_id,customer_id,dispatch_code,quantity,dispatched_at,document_reference", organization_id, branch_id)
                    related_dispatches = [row for row in dispatch_rows if int(row["lot_id"]) == lot_id] if dispatch_rows and "lot_id" in dispatch_rows[0] else []
                    if related_dispatches:
                        st.markdown("**Destinos que recibieron este lote**")
                        st.dataframe(pd.DataFrame([
                            {"Despacho": row["dispatch_code"],
                             "Cliente": customer_by_id.get(int(row["customer_id"]), {}).get("name", "—"),
                             "Cantidad": row["quantity"], "Fecha": row["dispatched_at"],
                             "Documento": row.get("document_reference") or "—"}
                            for row in related_dispatches
                        ]), use_container_width=True, hide_index=True)
            else:
                inputs = _load_rows(supabase, "foodtrace_production_inputs", "production_order_id,lot_id,quantity_consumed", organization_id)
                affected = [row for row in inputs if int(row["lot_id"]) == lot_id]
                if affected:
                    st.markdown("**Órdenes que consumieron este lote**")
                    orders = _load_rows(supabase, "foodtrace_production_orders", "id,order_code,output_lot_id,production_date", organization_id, branch_id)
                    order_by_id = {int(row["id"]): row for row in orders}
                    output_rows = []
                    for row in affected:
                        order = order_by_id.get(int(row["production_order_id"]))
                        if order:
                            output_rows.append({"Orden": order["order_code"], "Lote producido": order["output_lot_id"], "Fecha": order["production_date"]})
                    st.dataframe(pd.DataFrame(output_rows), use_container_width=True, hide_index=True)
                    output_lot_ids = {int(row["Lote producido"]) for row in output_rows}
                    dispatch_rows = _load_rows(supabase, "foodtrace_dispatches", "id,lot_id,customer_id,dispatch_code,quantity,dispatched_at,document_reference", organization_id, branch_id)
                    downstream = [row for row in dispatch_rows if int(row["lot_id"]) in output_lot_ids]
                    if downstream:
                        st.markdown("**Clientes / destinos que recibieron producto derivado**")
                        st.dataframe(pd.DataFrame([
                            {"Lote terminado": row["lot_id"],
                             "Despacho": row["dispatch_code"],
                             "Cliente": customer_by_id.get(int(row["customer_id"]), {}).get("name", "—"),
                             "Cantidad": row["quantity"], "Fecha": row["dispatched_at"]}
                            for row in downstream
                        ]), use_container_width=True, hide_index=True)
