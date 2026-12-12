"""Integrated data intake and connector workspace for PRI customer organizations.

Uploads are parsed in memory only. This first delivery provides safe file
inspection/mapping and connector setup guidance; it never stores credentials
or writes unreviewed external data into business tables.
"""
from __future__ import annotations

import io
import re
from typing import Any

import pandas as pd
import streamlit as st

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PREVIEW_ROWS = 10_000

ALIASES = {
    "sku": ["sku", "codigo", "codigo producto", "codigo articulo", "cod prod", "item", "item code", "product code", "plu"],
    "barcode": ["barcode", "codigo barras", "ean", "upc", "gtin"],
    "name": ["nombre", "producto", "descripcion", "descripción", "product", "product name", "description", "articulo"],
    "category": ["categoria", "familia", "category", "department", "departamento"],
    "brand": ["marca", "brand"],
    "unit": ["unidad", "um", "unit", "uom"],
    "stock_quantity": ["existencia", "stock", "inventario", "cantidad disponible", "on hand", "quantity"],
    "minimum_stock": ["stock minimo", "minimo", "minimum stock", "reorder point"],
    "sale_date": ["fecha", "fecha venta", "sale date", "date", "fecha documento"],
    "quantity_sold": ["cantidad vendida", "unidades vendidas", "qty sold", "quantity sold"],
    "unit_price": ["precio unitario", "unit price", "precio"],
    "total_amount": ["total", "importe", "monto", "total venta", "amount"],
    "customer": ["cliente", "customer", "razon social", "razón social", "punto de venta"],
    "supplier": ["proveedor", "supplier", "vendor"],
    "lot": ["lote", "batch", "lot number"],
    "expiry_date": ["vencimiento", "fecha vencimiento", "expiry", "expiration date"],
}

CONNECTOR_GROUPS = {
    "Punto de venta (POS)": ["Alegra POS", "Vendus", "Poster POS", "Lightspeed", "Square", "Shopify POS", "POS propio / exportación"],
    "ERP y gestión": ["Odoo", "SAP Business One", "Microsoft Dynamics 365", "Oracle NetSuite", "Softland", "ERP propio"],
    "Bases de datos": ["PostgreSQL", "MySQL / MariaDB", "Microsoft SQL Server", "Oracle Database"],
    "Integración técnica": ["API REST", "Webhooks HTTP", "SFTP / carpeta de intercambio"],
}


def _key(value: Any) -> str:
    value = str(value or "").strip().lower()
    value = re.sub(r"[^a-z0-9áéíóúñ ]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _suggest_mapping(columns: list[str]) -> dict[str, str]:
    normalized = {_key(column): str(column) for column in columns}
    mapping: dict[str, str] = {}
    for target, aliases in ALIASES.items():
        for alias in aliases:
            if _key(alias) in normalized:
                mapping[target] = normalized[_key(alias)]
                break
    return mapping


def _read_upload(uploaded) -> pd.DataFrame:
    raw = uploaded.getvalue()
    if not raw:
        raise ValueError("El archivo está vacío.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ValueError("El archivo supera el límite de 10 MB.")
    suffix = uploaded.name.lower().rsplit(".", 1)[-1]
    if suffix == "csv":
        errors = []
        for encoding in ("utf-8-sig", "utf-8", "latin-1"):
            try:
                return pd.read_csv(io.BytesIO(raw), encoding=encoding, sep=None, engine="python", dtype=str)
            except Exception as exc:
                errors.append(str(exc))
        raise ValueError("No se pudo interpretar el CSV. Verifica su codificación y separador.")
    if suffix in {"xlsx", "xls"}:
        try:
            return pd.read_excel(io.BytesIO(raw), dtype=str)
        except ImportError as exc:
            raise ValueError("Falta el motor de lectura de Excel. Verifica que openpyxl (XLSX) y xlrd (XLS) estén instalados.") from exc
        except Exception as exc:
            raise ValueError("No se pudo leer el libro Excel o su primera hoja.") from exc
    if suffix == "pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(raw))
            if len(reader.pages) > 100:
                raise ValueError("El PDF supera el límite de 100 páginas.")
            tables = []
            for page in reader.pages:
                text = page.extract_text() or ""
                for line in text.splitlines():
                    parts = re.split(r"\s{2,}|\t|\|", line.strip())
                    if len(parts) >= 2:
                        tables.append(parts)
            if not tables:
                raise ValueError("No se detectaron filas tabulares. Puede ser un PDF escaneado; requiere OCR.")
            width = max(len(row) for row in tables)
            rows = [row + [""] * (width - len(row)) for row in tables]
            return pd.DataFrame(rows[1:], columns=[str(x) for x in rows[0]])
        except ValueError:
            raise
        except ImportError as exc:
            raise ValueError("El lector PDF no está instalado en este despliegue.") from exc
        except Exception as exc:
            raise ValueError("No se pudo extraer texto tabular del PDF.") from exc
    raise ValueError("Formato no admitido. Usa CSV, XLSX, XLS o PDF.")


def _render_file_intake() -> None:
    st.markdown("#### Archivos y documentos")
    st.caption("Sube un archivo para inspeccionarlo, reconocer campos y preparar un mapeo. Los archivos se procesan en memoria y no se guardan.")
    uploaded = st.file_uploader(
        "Seleccionar archivo",
        type=["csv", "xlsx", "xls", "pdf"],
        max_upload_size=10,
        key="pri_universal_data_upload",
    )
    if uploaded is None:
        st.info("Formatos disponibles: CSV, Excel y PDF con texto seleccionable. Los PDF escaneados requieren OCR y no se importan automáticamente.")
        return
    try:
        frame = _read_upload(uploaded)
        if frame.empty:
            st.warning("El documento no contiene filas de datos.")
            return
        if len(frame) > MAX_PREVIEW_ROWS:
            st.error(f"El archivo tiene más de {MAX_PREVIEW_ROWS:,} filas. Divídelo en archivos más pequeños.")
            return
        st.success(f"Archivo leído: {len(frame):,} filas · {len(frame.columns):,} columnas.")
        st.dataframe(frame.head(15), use_container_width=True, hide_index=True)
        suggested = _suggest_mapping([str(column) for column in frame.columns])
        st.markdown("**Reconocimiento automático de campos**")
        if suggested:
            rows = [{"Campo PRI": target, "Columna detectada": source} for target, source in suggested.items()]
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.warning("No se reconocieron columnas automáticamente. Revisa los encabezados del archivo.")
        st.caption("Esta herramienta solo inspecciona y normaliza el archivo. Para registrar datos comerciales, utiliza la importación operativa disponible en este mismo módulo; no se realizan escrituras desde esta vista previa.")
        csv_bytes = frame.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            "Descargar datos normalizados como CSV",
            data=csv_bytes,
            file_name=f"{uploaded.name.rsplit('.', 1)[0]}_normalizado.csv",
            mime="text/csv",
            key="pri_download_normalized_upload",
        )
    except ValueError as exc:
        st.error(str(exc))


def _render_connector_catalog() -> None:
    st.markdown("#### Conectores externos")
    st.caption("Catálogo de conectividad previsto para la organización. Un conector solo se considera activo después de configurar credenciales y superar una prueba real.")
    for group, providers in CONNECTOR_GROUPS.items():
        with st.expander(group, expanded=group == "Punto de venta (POS)"):
            for provider in providers:
                st.markdown(f"- **{provider}**")
    st.info("La disponibilidad depende del proveedor, versión, API contratada, permisos y formato de exportación. No se simula una conexión ni se solicitan contraseñas en esta pantalla.")
    st.markdown("**Preparar una conexión**")
    with st.form("pri_connector_request_form"):
        group = st.selectbox("Tipo de sistema", list(CONNECTOR_GROUPS))
        provider = st.selectbox("Proveedor / tecnología", CONNECTOR_GROUPS[group])
        purpose = st.multiselect("Datos que se desean sincronizar", ["Productos", "Inventario", "Ventas", "Compras", "Clientes / puntos de venta", "Precios", "Lotes y vencimientos"])
        mode = st.selectbox("Frecuencia deseada", ["Manual", "Cada hora", "Diaria", "Casi en tiempo real (si el proveedor lo permite)"])
        submitted = st.form_submit_button("Preparar ficha de integración")
    if submitted:
        st.session_state["pri_connector_draft"] = {"group": group, "provider": provider, "purpose": purpose, "mode": mode}
    draft = st.session_state.get("pri_connector_draft")
    if draft:
        st.success("Ficha de integración preparada. Aún no existe una conexión autenticada.")
        st.json(draft)


def _render_api_webhooks() -> None:
    st.markdown("#### API, webhooks y sincronización")
    st.warning("La recepción y el envío de datos requieren habilitar endpoints autenticados en el entorno de PRI. No publiques URLs ni claves hasta completar esa configuración.")
    st.markdown("**Contrato recomendado para intercambio**")
    st.code(
        '{\n'
        '  "event": "inventory.updated",\n'
        '  "source": "erp_cliente",\n'
        '  "occurred_at": "2026-12-12T12:00:00Z",\n'
        '  "organization_external_id": "CLIENTE-001",\n'
        '  "data": { "sku": "SKU-001", "quantity": 125 }\n'
        '}',
        language="json",
    )
    st.markdown("- API REST: endpoints autenticados para productos, inventario, ventas y clientes.")
    st.markdown("- Webhooks: firma HMAC, timestamp, protección contra repetición e idempotencia.")
    st.markdown("- Sincronización: cursor incremental, reintentos con backoff y registro de errores.")
    st.caption("Estado actual: diseño de contrato y catálogo. Los endpoints no se anuncian como desplegados hasta publicar y probar el servicio receptor.")


def render_integrated_data_center(supabase, principal: dict, selected_branches: list[dict]) -> None:
    """Embed the integration center inside the existing Importaciones workspace."""
    readable = [
        branch for branch in selected_branches
        if isinstance(branch, dict) and branch.get("id") is not None
    ]
    if not readable:
        return
    st.subheader("Centro de Integración de Datos")
    st.caption("Espacio común de PRI para importar archivos y preparar conexiones con sistemas comerciales, operativos y empresariales.")
    tabs = st.tabs(["Archivos", "POS y ERP", "Bases de datos", "API y webhooks"])
    with tabs[0]:
        _render_file_intake()
    with tabs[1]:
        _render_connector_catalog()
    with tabs[2]:
        st.markdown("#### Conectores de bases de datos")
        st.markdown("- PostgreSQL · MySQL / MariaDB · Microsoft SQL Server · Oracle Database")
        st.warning("Las conexiones directas requieren acceso de red, usuario de solo lectura, lista de IP permitidas y validación de esquema. No introduzcas contraseñas en esta demo.")
        st.markdown("**Arquitectura de conexión prevista**")
        st.code("PRI Integration Worker → conexión TLS → usuario read-only → vistas/tablas autorizadas → staging de validación → confirmación del Owner", language="text")
        st.caption("No se abre una conexión externa desde Streamlit ni se almacenan credenciales en el navegador.")
    with tabs[3]:
        _render_api_webhooks()
