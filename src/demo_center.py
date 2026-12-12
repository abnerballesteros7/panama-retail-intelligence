"""Interactive Demo Center backed only by the isolated synthetic SQLite store."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from src.demo_store import DemoStoreError, get_demo_store


def _money(value: float) -> str:
    return f"$ {float(value):,.2f}"


def _run(operation, success: str) -> None:
    try:
        result = operation()
        st.success(success)
        if result is not None:
            st.session_state["pri_demo_last_result"] = result
        st.rerun()
    except (DemoStoreError, ValueError, TypeError) as exc:
        st.error(str(exc))


def _products_frame(products: list[dict]) -> pd.DataFrame:
    rows = []
    for item in products:
        rows.append({
            "SKU": item["sku"],
            "Producto": item["name"],
            "Categoría": item["category"],
            "Unidad": item["unit"],
            "Existencia": item["stock"],
            "Stock mínimo": item["min_stock"],
            "Precio": item["price"],
            "Estado": "Activo" if item["is_active"] else "Inactivo",
        })
    return pd.DataFrame(rows)



def _demo_ai_reply(store, question: str, history: list[dict]) -> str:
    """Answer using only the current synthetic DemoStore snapshot."""
    from src.pri_ai_core.providers import (
        ProviderError, ProviderRequest, create_provider,
    )
    import json

    try:
        api_key = str(st.secrets.get("QWEN_API_KEY", "")).strip()
        base_url = str(st.secrets.get("QWEN_BASE_URL", "")).strip()
    except Exception:
        api_key, base_url = "", ""
    if not api_key or not base_url:
        raise DemoStoreError(
            "PRI AI Demo no está configurado. El administrador debe revisar "
            "QWEN_API_KEY y QWEN_BASE_URL en Streamlit Secrets."
        )

    snapshot = {
        "summary": store.dashboard_summary(),
        "products": store.list_products(include_inactive=True)[:80],
        "sales": store.list_sales()[:30],
        "inventory_movements": store.list_movements()[:30],
        "foodtrace_lots": store.list_lots()[:30],
    }
    system_instruction = (
        "Eres PRI AI dentro del Demo Center de Panama Retail Intelligence. "
        "Responde en español, de forma clara y profesional. Solo puedes usar "
        "el conjunto de datos sintéticos incluido en esta solicitud. No tienes "
        "acceso a clientes, organizaciones reales, Supabase ni internet. "
        "No inventes cifras, fechas, productos, ventas ni movimientos. Si el "
        "snapshot no contiene la información solicitada, dilo explícitamente. "
        "Aclara cuando una lista está limitada a los registros recientes "
        "incluidos en el contexto. No ejecutes ni solicites herramientas, SQL "
        "ni operaciones de escritura. Esta conversación es exclusivamente "
        "analítica y de solo lectura."
        "\n\nSNAPSHOT SINTÉTICO ACTUAL:\n"
        + json.dumps(snapshot, ensure_ascii=False, default=str)
    )
    safe_history = []
    for item in history[-8:]:
        if isinstance(item, dict) and item.get("role") in {"user", "assistant"}:
            text_value = str(item.get("content") or "").strip()
            if text_value:
                safe_history.append({
                    "role": item["role"],
                    "content": text_value[:2000],
                })
    messages = tuple(safe_history + [{"role": "user", "content": question[:2000]}])
    provider = create_provider(
        "qwen",
        api_key=api_key,
        model="@cf/qwen/qwen3.8-27b",
        base_url=base_url,
    )
    try:
        response = provider.generate(ProviderRequest(
            system_instruction=system_instruction,
            messages=messages,
            tools=(),
            temperature=0.2,
            max_output_tokens=700,
        ))
        if response.tool_calls:
            raise ProviderError(
                "PRI AI Demo intentó solicitar una herramienta no habilitada."
            )
        if not isinstance(response.text, str) or not response.text.strip():
            raise ProviderError("PRI AI Demo no devolvió una respuesta de texto.")
        return response.text.strip()
    finally:
        close = getattr(provider, "close", None)
        if callable(close):
            close()

def show_demo_center() -> None:
    """Render the interactive public demo; no Supabase client is imported."""
    store = get_demo_store()
    st.markdown(
        """
        <style>
        .stApp{background:#0b1420}
        [data-testid="stSidebar"]{background:#0e1b2a}
        .block-container{max-width:1500px;padding-top:1.4rem}
        .pri-demo-kicker{color:#45cdbb;font-size:.72rem;font-weight:800;letter-spacing:.18em}
        .pri-demo-title{font-size:2.35rem;font-weight:850;letter-spacing:-.05em;margin:.15rem 0}
        .pri-demo-note{color:#a8b9c9;margin-bottom:1.2rem}
        </style>
        <div class="pri-demo-kicker">PANAMA RETAIL INTELLIGENCE · ENTORNO INTERACTIVO</div>
        <div class="pri-demo-title">PRI Demo Center</div>
        <div class="pri-demo-note">Explora el flujo operativo con información sintética aislada. Ningún dato de clientes se consulta ni modifica.</div>
        """,
        unsafe_allow_html=True,
    )
    st.sidebar.caption("PRI · DEMO CENTER")
    st.sidebar.warning("Entorno de demostración. Utiliza únicamente información de ejemplo.")
    if st.sidebar.button("Cerrar sesión de demostración", use_container_width=True, key="pri_demo_logout"):
        from src.demo_auth import logout_demo
        logout_demo()
        st.rerun()

    summary = store.dashboard_summary()
    products = store.list_products(include_inactive=True)
    active_products = [p for p in products if p["is_active"]]
    low_stock = [p for p in active_products if p["stock"] <= p["min_stock"]]
    sales = store.list_sales()

    kpis = st.columns(4)
    kpis[0].metric("Productos activos", summary["products"])
    kpis[1].metric("Alertas de stock", summary["low_stock"])
    kpis[2].metric("Ventas registradas", summary["tickets"])
    kpis[3].metric("Ingresos de demostración", _money(summary["revenue"]))

    tabs = st.tabs([
        "Resumen", "Productos", "Ventas", "Inventario",
        "Importar CSV", "Precios", "Reportes", "FoodTrace", "PRI Intelligence",
    ])

    with tabs[0]:
        left, right = st.columns([1.25, 1])
        with left:
            st.subheader("Existencias por producto")
            frame = _products_frame(active_products)
            if not frame.empty:
                st.bar_chart(frame.set_index("Producto")[["Existencia"]], use_container_width=True)
            else:
                st.info("Todavía no hay productos.")
        with right:
            st.subheader("Alertas de stock mínimo")
            if low_stock:
                st.dataframe(
                    pd.DataFrame([{"SKU": p["sku"], "Producto": p["name"],
                                   "Existencia": p["stock"], "Mínimo": p["min_stock"]}
                                  for p in low_stock]),
                    use_container_width=True, hide_index=True,
                )
            else:
                st.success("No hay productos por debajo del mínimo.")
        st.subheader("Últimas ventas")
        if sales:
            st.dataframe(pd.DataFrame(sales).head(10), use_container_width=True, hide_index=True)
        else:
            st.info("Registra una venta en la pestaña Ventas para ver actividad.")

    with tabs[1]:
        st.subheader("Catálogo de productos")
        search = st.text_input("Buscar por SKU, nombre o categoría", key="pri_demo_product_search")
        include_inactive = st.checkbox("Incluir productos inactivos", value=True)
        current = store.list_products(search, include_inactive=include_inactive)
        st.dataframe(_products_frame(current), use_container_width=True, hide_index=True)
        with st.expander("Crear producto", expanded=False):
            with st.form("pri_demo_create_product"):
                c1, c2 = st.columns(2)
                sku = c1.text_input("SKU *")
                name = c2.text_input("Nombre *")
                category = c1.text_input("Categoría")
                unit = c2.selectbox("Unidad", ["unidad", "pieza", "kg", "g", "L", "ml", "caja", "paquete"])
                c1, c2, c3 = st.columns(3)
                stock = c1.number_input("Existencia inicial", min_value=0.0, value=0.0)
                minimum = c2.number_input("Stock mínimo", min_value=0.0, value=0.0)
                price = c3.number_input("Precio ($)", min_value=0.0, value=0.0, step=0.01)
                submitted = st.form_submit_button("Crear producto", use_container_width=True)
            if submitted:
                _run(lambda: store.create_product(sku, name, category, unit,
                    initial_stock=stock, min_stock=minimum, price=price), "Producto creado.")

        with st.expander("Editar o desactivar producto", expanded=False):
            if current:
                options = {f'{p["sku"]} · {p["name"]}': p for p in current}
                selected_label = st.selectbox("Producto", list(options), key="pri_demo_edit_select")
                selected = options[selected_label]
                with st.form("pri_demo_edit_product"):
                    c1, c2 = st.columns(2)
                    edit_sku = c1.text_input("SKU", value=selected["sku"])
                    edit_name = c2.text_input("Nombre", value=selected["name"])
                    edit_category = c1.text_input("Categoría", value=selected["category"])
                    edit_unit = c2.text_input("Unidad", value=selected["unit"])
                    edit_min = st.number_input("Stock mínimo", min_value=0.0,
                                               value=float(selected["min_stock"]))
                    active = st.checkbox("Producto activo", value=bool(selected["is_active"]))
                    save = st.form_submit_button("Guardar cambios", use_container_width=True)
                if save:
                    _run(lambda: store.update_product(selected["id"], sku=edit_sku,
                        name=edit_name, category=edit_category, unit=edit_unit,
                        min_stock=edit_min, is_active=active), "Producto actualizado.")
            else:
                st.info("No hay productos para editar.")

    with tabs[2]:
        st.subheader("Registrar venta")
        sellable = [p for p in active_products if p["stock"] > 0]
        if sellable:
            options = {f'{p["sku"]} · {p["name"]} (disp. {p["stock"]:g})': p for p in sellable}
            with st.form("pri_demo_sale_form"):
                chosen = st.selectbox("Producto", list(options))
                item = options[chosen]
                quantity = st.number_input("Cantidad", min_value=0.01, max_value=float(item["stock"]),
                                           value=1.0, step=1.0)
                price = st.number_input("Precio unitario ($)", min_value=0.0,
                                        value=float(item["price"] or 0), step=0.01)
                submit_sale = st.form_submit_button("Registrar venta y generar ticket", use_container_width=True)
            if submit_sale:
                try:
                    ticket = store.register_sale([
                        {"product_id": item["id"], "quantity": quantity, "unit_price": price}
                    ])
                    st.success("Venta registrada. Inventario actualizado.")
                    st.code(f"Ticket: {ticket}")
                    st.rerun()
                except DemoStoreError as exc:
                    st.error(str(exc))
        else:
            st.info("No hay existencias disponibles para vender.")
        st.subheader("Historial de tickets")
        if sales:
            st.dataframe(pd.DataFrame(sales), use_container_width=True, hide_index=True)
        else:
            st.info("Todavía no hay ventas.")

    with tabs[3]:
        st.subheader("Entradas, salidas y ajustes")
        if active_products:
            options = {f'{p["sku"]} · {p["name"]} (stock {p["stock"]:g})': p for p in active_products}
            with st.form("pri_demo_inventory_form"):
                choice = st.selectbox("Producto", list(options))
                product = options[choice]
                movement = st.radio("Tipo de movimiento", ["Entrada", "Salida"], horizontal=True)
                amount = st.number_input("Cantidad", min_value=0.01, value=1.0, step=1.0)
                reason = st.text_input("Motivo", placeholder="Recepción, merma, ajuste...")
                submit_movement = st.form_submit_button("Registrar movimiento", use_container_width=True)
            if submit_movement:
                delta = amount if movement == "Entrada" else -amount
                _run(lambda: store.adjust_inventory(product["id"], delta, reason),
                     "Movimiento registrado.")
        st.subheader("Movimientos recientes")
        movements = store.list_movements()
        if movements:
            st.dataframe(pd.DataFrame(movements), use_container_width=True, hide_index=True)
        else:
            st.info("Sin movimientos.")

    with tabs[4]:
        st.subheader("Importación de productos")
        st.caption("Columnas requeridas: sku, name, category, unit, price, initial_stock, min_stock")
        template = "sku,name,category,unit,price,initial_stock,min_stock\nCSV-001,Producto ejemplo,Abarrotes,unidad,2.50,20,5\n"
        st.download_button("Descargar plantilla CSV", template.encode("utf-8-sig"),
                           "plantilla_productos_pri.csv", "text/csv")
        upload = st.file_uploader("Seleccionar archivo CSV", type=["csv"], key="pri_demo_csv_upload")
        if upload is not None and st.button("Validar e importar CSV", key="pri_demo_import_button"):
            try:
                result = store.import_products_csv(upload.name, upload.getvalue().decode("utf-8-sig"))
                st.success(f'Importación finalizada: {result["processed"]} correctas, {result["failed"]} con errores.')
                if result["errors"]:
                    st.dataframe(pd.DataFrame(result["errors"]), use_container_width=True, hide_index=True)
                st.rerun()
            except (UnicodeDecodeError, DemoStoreError) as exc:
                st.error(str(exc))

    with tabs[5]:
        st.subheader("Actualización de precios")
        if active_products:
            options = {f'{p["sku"]} · {p["name"]}': p for p in active_products}
            with st.form("pri_demo_price_form"):
                choice = st.selectbox("Producto", list(options), key="pri_demo_price_product")
                item = options[choice]
                price = st.number_input("Nuevo precio ($)", min_value=0.0,
                                        value=float(item["price"] or 0), step=0.01)
                submit_price = st.form_submit_button("Guardar nuevo precio", use_container_width=True)
            if submit_price:
                _run(lambda: store.set_price(item["id"], price), "Precio actualizado.")
        st.dataframe(_products_frame(active_products), use_container_width=True, hide_index=True)

    with tabs[6]:
        st.subheader("Reportes")
        report_products = _products_frame(active_products)
        report_sales = pd.DataFrame(sales)
        report_movements = pd.DataFrame(store.list_movements())
        c1, c2, c3 = st.columns(3)
        c1.download_button("Descargar productos", report_products.to_csv(index=False).encode("utf-8-sig"),
                           "reporte_productos.csv", "text/csv", use_container_width=True)
        c2.download_button("Descargar ventas", report_sales.to_csv(index=False).encode("utf-8-sig"),
                           "reporte_ventas.csv", "text/csv", use_container_width=True, disabled=report_sales.empty)
        c3.download_button("Descargar movimientos", report_movements.to_csv(index=False).encode("utf-8-sig"),
                           "reporte_inventario.csv", "text/csv", use_container_width=True, disabled=report_movements.empty)
        st.caption("Los reportes se generan desde las operaciones realizadas dentro de esta demostración.")

    with tabs[7]:
        st.subheader("FoodTrace · Lotes y trazabilidad")
        st.caption("Registra recepciones y movimientos por lote. Los saldos se reflejan también en el inventario general.")
        if active_products:
            product_options = {f'{p["sku"]} · {p["name"]}': p for p in active_products}
            with st.form("pri_demo_create_lot"):
                product_label = st.selectbox("Producto", list(product_options))
                lot_code = st.text_input("Código de lote")
                supplier = st.text_input("Proveedor")
                c1, c2, c3 = st.columns(3)
                received_on = c1.date_input("Fecha de recepción")
                expires_on = c2.date_input("Fecha de vencimiento")
                lot_quantity = c3.number_input("Cantidad recibida", min_value=0.01, value=1.0)
                create_lot = st.form_submit_button("Registrar recepción del lote", use_container_width=True)
            if create_lot:
                try:
                    store.create_lot(product_options[product_label]["id"], lot_code, supplier,
                                     received_on.isoformat(), expires_on.isoformat(), lot_quantity)
                    st.success("Lote recibido y existencia general actualizada.")
                    st.rerun()
                except DemoStoreError as exc:
                    st.error(str(exc))
        lots = store.list_lots()
        if lots:
            lot_frame = pd.DataFrame([{
                "Lote": lot["lot_code"], "SKU": lot["sku"], "Producto": lot["name"],
                "Proveedor": lot["supplier"], "Recepción": lot["received_on"],
                "Vencimiento": lot["expires_on"], "Saldo": lot["balance"],
                "Estado": lot["status"],
            } for lot in lots])
            st.dataframe(lot_frame, use_container_width=True, hide_index=True)
            lot_options = {f'{lot["lot_code"]} · {lot["name"]} (saldo {lot["balance"]:g})': lot
                           for lot in lots if lot["balance"] > 0}
            if lot_options:
                with st.form("pri_demo_lot_movement"):
                    lot_label = st.selectbox("Lote", list(lot_options))
                    lot = lot_options[lot_label]
                    action = st.selectbox("Movimiento", ["Traslado de salida", "Traslado de entrada", "Despacho"])
                    lot_amount = st.number_input("Cantidad", min_value=0.01, value=1.0)
                    destination = st.text_input("Destino / punto de venta")
                    lot_reason = st.text_input("Motivo")
                    move = st.form_submit_button("Registrar movimiento de lote", use_container_width=True)
                if move:
                    kind = {"Traslado de salida": "transfer_out",
                            "Traslado de entrada": "transfer_in",
                            "Despacho": "dispatch"}[action]
                    delta = lot_amount if kind == "transfer_in" else -lot_amount
                    try:
                        store.move_lot(lot["id"], delta, kind, destination, lot_reason)
                        st.success("Movimiento de lote registrado.")
                        st.rerun()
                    except DemoStoreError as exc:
                        st.error(str(exc))
        else:
            st.info("Todavía no hay lotes. Registra una recepción para comenzar la trazabilidad.")

    with tabs[8]:
        st.subheader("PRI Intelligence")
        st.info("El análisis descriptivo se alimenta de las ventas y movimientos registrados en esta demo.")
        if sales:
            sales_df = pd.DataFrame(sales)
            st.metric("Ingresos acumulados", _money(sales_df["total"].sum()))
            st.metric("Tickets", len(sales_df))
            st.bar_chart(sales_df.set_index("ticket_number")[["total"]], use_container_width=True)
        else:
            st.info("Registra ventas para habilitar los indicadores.")

        st.divider()
        st.subheader("PRI AI · Consulta inteligente de demostración")
        st.caption("El asistente analiza exclusivamente el snapshot sintético del Demo Center. No consulta Supabase ni datos de clientes.")
        ai_history = st.session_state.setdefault("pri_demo_ai_history", [])
        for message in ai_history[-12:]:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])
        question = st.chat_input(
            "Pregunta sobre productos, ventas, inventario o lotes de esta demo…",
            key="pri_demo_ai_input",
        )
        if question:
            previous_history = ai_history[-10:]
            ai_history.append({"role": "user", "content": question})
            with st.chat_message("user"):
                st.markdown(question)
            with st.chat_message("assistant"):
                with st.spinner("PRI AI está analizando los datos sintéticos…"):
                    try:
                        answer = _demo_ai_reply(store, question, previous_history)
                    except Exception as exc:
                        answer = (
                            "No pude completar el análisis de demostración. "
                            + str(exc)
                        )
                st.markdown(answer)
            ai_history.append({"role": "assistant", "content": answer})
            st.session_state["pri_demo_ai_history"] = ai_history[-24:]

    st.divider()
    with st.expander("Restablecer demostración", expanded=False):
        st.warning("Esta acción elimina las operaciones realizadas en este entorno y restaura los datos sintéticos iniciales.")
        confirm = st.checkbox("Confirmo que deseo restablecer los datos de demostración.", key="pri_demo_reset_confirm")
        if st.button("Restablecer Demo Center", disabled=not confirm, type="primary"):
            store.reset()
            st.success("Datos sintéticos restaurados.")
            st.rerun()
