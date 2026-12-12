"""Organization-neutral integration center embedded in PRI Importaciones.

This module exposes file inspection and integration setup guidance globally.
It does not claim external connectors are live or store credentials.
"""
from __future__ import annotations

import io
import re
from typing import Any

import pandas as pd
import streamlit as st

MAX_BYTES = 10 * 1024 * 1024
CONNECTORS = {
    "POS": ["Alegra POS", "Vendus", "Poster POS", "Lightspeed", "Square", "Shopify POS", "POS propio"],
    "ERP": ["Odoo", "SAP Business One", "Microsoft Dynamics 365", "Oracle NetSuite", "Softland", "ERP propio"],
    "Bases de datos": ["PostgreSQL", "MySQL / MariaDB", "Microsoft SQL Server", "Oracle Database"],
    "Intercambio": ["API REST", "Webhooks HTTP", "SFTP", "Archivos CSV / Excel programados"],
}
DATASETS = ["Productos", "Inventario", "Ventas", "Compras", "Clientes / puntos de venta", "Precios", "Lotes y vencimientos"]


def _read_pdf_preview(content: bytes) -> pd.DataFrame:
    if not content or len(content) > MAX_BYTES:
        raise ValueError("El PDF está vacío o supera el límite de 10 MB.")
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(content))
        if len(reader.pages) > 50:
            raise ValueError("El PDF supera el límite de 50 páginas para vista previa.")
        extracted = []
        for page_number, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            for line in text.splitlines():
                cells = re.split(r"\s{2,}|\t|\|", line.strip())
                if len(cells) > 1:
                    extracted.append({"Página": page_number, "Texto detectado": " | ".join(cells)})
        if not extracted:
            raise ValueError("No se detectó texto tabular. Los PDF escaneados requieren OCR.")
        return pd.DataFrame(extracted)
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("No se pudo leer el PDF. Comprueba que no esté protegido o dañado.") from error


def _file_tools() -> None:
    st.markdown("#### Lectura y preparación de archivos")
    st.caption("La importación operativa acepta CSV y Excel XLSX. Los PDF se pueden inspeccionar; no se cargan directamente en tablas comerciales.")
    file = st.file_uploader(
        "Inspeccionar PDF o documento",
        type=["pdf"],
        max_upload_size=10,
        key="pri_global_pdf_preview",
    )
    if file is not None:
        try:
            preview = _read_pdf_preview(file.getvalue())
            st.success(f"Texto tabular detectado: {len(preview):,} líneas.")
            st.dataframe(preview.head(30), use_container_width=True, hide_index=True)
            st.caption("La extracción de texto es orientativa. Requiere revisión humana y mapeo antes de convertirla en datos operativos.")
        except ValueError as error:
            st.error(str(error))
    st.info("Para cargar productos, ventas, inventario, precios o tickets, utiliza el importador operativo de esta misma página: CSV o XLSX, con permisos, validación, confirmación e historial.")


def _connector_tools(scope: dict[str, Any]) -> None:
    st.markdown("#### Catálogo de conectores")
    st.caption("Opciones comunes para retail, distribución y consumo masivo. La disponibilidad depende del proveedor y de sus permisos/API.")
    for family, providers in CONNECTORS.items():
        with st.expander(family, expanded=False):
            st.write(" · ".join(providers))
    branch_id = str(scope.get("id") or "scope")
    with st.form(f"pri_global_connector_request_{branch_id}"):
        family = st.selectbox("Tipo de sistema", list(CONNECTORS), key=f"pri_global_family_{branch_id}")
        provider = st.selectbox("Proveedor / tecnología", CONNECTORS[family], key=f"pri_global_provider_{branch_id}_{family}")
        datasets = st.multiselect("Información requerida", DATASETS, key=f"pri_global_data_{branch_id}")
        frequency = st.selectbox("Frecuencia deseada", ["Manual", "Cada hora", "Diaria", "Casi en tiempo real (si el proveedor lo permite)"], key=f"pri_global_frequency_{branch_id}")
        submitted = st.form_submit_button("Preparar ficha técnica")
    if submitted:
        st.session_state[f"pri_global_connector_draft_{branch_id}"] = {
            "system_type": family, "provider": provider, "datasets": datasets, "frequency": frequency
        }
    draft = st.session_state.get(f"pri_global_connector_draft_{branch_id}")
    if draft:
        st.success("Ficha preparada para evaluación técnica; todavía no representa una conexión activa.")
        st.json(draft)


def _api_tools() -> None:
    st.markdown("#### API, webhooks y sincronización")
    st.code(
        '{\n  "event": "inventory.updated",\n  "source": "external_system",\n'
        '  "occurred_at": "2026-12-12T12:00:00Z",\n  "external_id": "ITEM-001",\n'
        '  "data": {"sku": "SKU-001", "quantity": 125}\n}',
        language="json",
    )
    st.markdown(
        "- API REST: intercambio autenticado de productos, inventario, ventas y clientes.\n"
        "- Webhooks: firma HMAC, marca temporal, idempotencia y protección contra repetición.\n"
        "- SFTP: intercambio de archivos con claves y rutas restringidas.\n"
        "- Sincronización: cursores incrementales, reintentos controlados y registro de errores."
    )
    st.warning("Los endpoints y conectores externos requieren implementación, secretos en el entorno servidor, autorización del proveedor y pruebas. No se solicitan ni almacenan credenciales en esta pantalla.")


def render_global_integration_center(scope: dict[str, Any]) -> None:
    """Render common integration capabilities for every authorized organization."""
    st.divider()
    st.subheader("Centro de Integración de Datos")
    st.caption("Herramientas comunes de PRI para importar archivos y preparar conexiones con sistemas externos. El acceso a datos continúa limitado por los permisos y la organización seleccionada.")
    tabs = st.tabs(["Archivos y documentos", "POS y ERP", "Bases de datos", "API y sincronización"])
    with tabs[0]:
        _file_tools()
    with tabs[1]:
        _connector_tools(scope)
    with tabs[2]:
        st.markdown("#### Motores compatibles a evaluar")
        st.write("PostgreSQL · MySQL / MariaDB · Microsoft SQL Server · Oracle Database")
        st.markdown("Arquitectura recomendada: worker de integración → conexión TLS → usuario de solo lectura → vistas autorizadas → validación → importación confirmada.")
        st.warning("Las conexiones directas requieren autorización, red permitida, credenciales de servidor y pruebas. No introduzcas contraseñas en la aplicación.")
    with tabs[3]:
        _api_tools()
