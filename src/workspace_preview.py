"""Read-only, synthetic preview of the customer workspace for Super Admin.

This module intentionally does not create a Supabase client or call customer
tables. Every value displayed here is illustrative and cannot be persisted.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st


ROLE_LABELS = {
    "owner": "Owner",
    "manager": "Manager",
    "analyst": "Analyst",
    "employee": "Employee",
}

ROLE_DESCRIPTIONS = {
    "owner": "Visión completa de la organización y sus sucursales autorizadas.",
    "manager": "Supervisión de la operación diaria y administración operativa.",
    "analyst": "Consulta de indicadores y análisis empresarial, sin edición.",
    "employee": "Consulta de información operativa de su sucursal asignada.",
}

PAGE_PERMISSIONS = {
    "Ventas": "sales.read",
    "Inventario": "inventory.read",
    "Productos": "products.read",
    "Importaciones": "imports.read",
    "Precios": "prices.read",
    "Reportes": "reports.read",
}

ROLE_PERMISSIONS = {
    "owner": {
        "sales.read", "inventory.read", "products.read",
        "imports.read", "prices.read", "reports.read",
    },
    "manager": {
        "sales.read", "inventory.read", "products.read",
        "imports.read", "prices.read", "reports.read",
    },
    "analyst": {
        "sales.read", "inventory.read", "products.read",
        "imports.read", "prices.read", "reports.read",
    },
    "employee": {"sales.read", "inventory.read", "products.read"},
}

SAMPLE_SALES = [
    {"Fecha": "2026-11-24", "Ingresos": 1845.50, "Unidades": 312},
    {"Fecha": "2026-11-25", "Ingresos": 2130.25, "Unidades": 354},
    {"Fecha": "2026-11-26", "Ingresos": 1978.00, "Unidades": 329},
    {"Fecha": "2026-11-27", "Ingresos": 2460.75, "Unidades": 401},
    {"Fecha": "2026-11-28", "Ingresos": 2315.20, "Unidades": 378},
    {"Fecha": "2026-11-29", "Ingresos": 2688.90, "Unidades": 436},
]
SAMPLE_PRODUCTS = [
    {"SKU": "DEMO-001", "Producto": "Arroz especial 5 lb", "Categoría": "Abarrotes", "Estado": "Activo"},
    {"SKU": "DEMO-002", "Producto": "Aceite vegetal 1 L", "Categoría": "Abarrotes", "Estado": "Activo"},
    {"SKU": "DEMO-003", "Producto": "Leche entera 1 L", "Categoría": "Lácteos", "Estado": "Activo"},
    {"SKU": "DEMO-004", "Producto": "Café molido 250 g", "Categoría": "Bebidas", "Estado": "Activo"},
]
SAMPLE_INVENTORY = [
    {"Producto": "Arroz especial 5 lb", "Existencia": 42, "Mínimo": 20, "Estado": "Disponible"},
    {"Producto": "Aceite vegetal 1 L", "Existencia": 8, "Mínimo": 12, "Estado": "Reponer"},
    {"Producto": "Leche entera 1 L", "Existencia": 6, "Mínimo": 18, "Estado": "Reponer"},
    {"Producto": "Café molido 250 g", "Existencia": 31, "Mínimo": 10, "Estado": "Disponible"},
]
SAMPLE_IMPORTS = [
    {"Archivo": "catalogo_noviembre.csv", "Tipo": "Productos", "Estado": "Completada", "Procesadas": 125, "Fallidas": 2},
    {"Archivo": "inventario_29nov.csv", "Tipo": "Inventario", "Estado": "Completada", "Procesadas": 84, "Fallidas": 0},
]
SAMPLE_PRICES = [
    {"Producto": "Arroz especial 5 lb", "Precio": "$ 4.85", "Fuente": "Importación"},
    {"Producto": "Aceite vegetal 1 L", "Precio": "$ 2.75", "Fuente": "Manual"},
    {"Producto": "Leche entera 1 L", "Precio": "$ 1.45", "Fuente": "Importación"},
]


def preview_permissions(role: str) -> set[str]:
    """Return illustrative read permissions for the selected customer role."""
    normalized = str(role or "").strip().lower()
    if normalized not in ROLE_PERMISSIONS:
        raise ValueError("Rol de demostración no válido.")
    permissions = set(ROLE_PERMISSIONS[normalized])
    if normalized == "owner":
        permissions.add("organization.manage")
    return permissions


def preview_navigation(role: str) -> list[str]:
    """Build the core illustrative pages for the selected preview role.

    This intentionally simplified demo does not mirror every live workspace
    module; the authenticated workspace derives its complete navigation from
    Security Engine permissions.
    """
    permissions = preview_permissions(role)
    pages = ["Inicio"]
    pages.extend(
        page for page, permission in PAGE_PERMISSIONS.items()
        if permission in permissions
    )
    if "organization.manage" in permissions:
        pages.append("Organización")
    pages.append("PRI AI")
    return pages


def _render_overview(role: str, permissions: set[str]) -> None:
    st.subheader("Resumen de la operación")
    metrics: list[tuple[str, str, str]] = []
    if "sales.read" in permissions:
        metrics.extend([
            ("INGRESOS DEL PERÍODO", "$ 13,418.60", "6 días de muestra"),
            ("UNIDADES VENDIDAS", "2,210", "Unidades registradas"),
        ])
    if "products.read" in permissions:
        metrics.append(("PRODUCTOS", "128", "Catálogo demostrativo"))
    if "inventory.read" in permissions:
        metrics.append(("ALERTAS DE STOCK", "2", "En o por debajo del mínimo"))
    if "imports.read" in permissions:
        metrics.append(("IMPORTACIONES", "2", "Archivos de muestra"))

    columns = st.columns(min(4, len(metrics)))
    for index, (label, value, detail) in enumerate(metrics):
        with columns[index % len(columns)]:
            st.caption(label)
            st.subheader(value)
            st.caption(detail)

    if "sales.read" in permissions:
        frame = pd.DataFrame(SAMPLE_SALES)
        st.markdown("#### Tendencia de ventas")
        st.line_chart(frame.set_index("Fecha")[["Ingresos"]])
        st.dataframe(frame, use_container_width=True, hide_index=True)
    elif "inventory.read" in permissions:
        st.markdown("#### Estado del inventario")
        st.dataframe(SAMPLE_INVENTORY, use_container_width=True, hide_index=True)


def _render_page(page: str, role: str, permissions: set[str], branch: str) -> None:
    if page == "Inicio":
        _render_overview(role, permissions)
    elif page == "Ventas":
        st.subheader("Rendimiento de ventas")
        st.metric("Ingresos de muestra", "$ 13,418.60")
        st.metric("Unidades vendidas", "2,210")
        st.line_chart(pd.DataFrame(SAMPLE_SALES).set_index("Fecha")[["Ingresos"]])
    elif page == "Inventario":
        st.subheader("Inventario y reposición")
        st.dataframe(SAMPLE_INVENTORY, use_container_width=True, hide_index=True)
    elif page == "Productos":
        st.subheader("Catálogo de productos")
        st.dataframe(SAMPLE_PRODUCTS, use_container_width=True, hide_index=True)
        st.info("En el Workspace real, Owner y Manager pueden administrar productos según sus permisos.")
    elif page == "Importaciones":
        st.subheader("Historial de importaciones")
        st.dataframe(SAMPLE_IMPORTS, use_container_width=True, hide_index=True)
        st.caption("La carga de archivos está deshabilitada en esta vista previa.")
    elif page == "Precios":
        st.subheader("Historial de precios")
        st.dataframe(SAMPLE_PRICES, use_container_width=True, hide_index=True)
    elif page == "Reportes":
        st.subheader("Reportes empresariales")
        st.dataframe(pd.DataFrame(SAMPLE_SALES), use_container_width=True, hide_index=True)
        st.caption("Los reportes reales se limitan al alcance autorizado de cada usuario.")
    elif page == "Organización":
        st.subheader("Resumen de organización")
        st.dataframe(
            [
                {"Organización": "Supermercado Demo S.A.", "Estado": "Activa", "Plan": "PRO"},
                {"Organización": "Sucursal Santiago", "Estado": "Activa", "Tipo": "Sucursal"},
                {"Organización": "Sucursal Chitré", "Estado": "Activa", "Tipo": "Sucursal"},
            ],
            use_container_width=True,
            hide_index=True,
        )
        st.info("La administración de cuentas de usuario permanece reservada al Super Admin.")
    elif page == "PRI AI":
        st.subheader("PRI AI")
        st.info(
            "La vista previa muestra únicamente la navegación disponible. "
            "Las funciones internas de PRI AI no se ejecutan desde este entorno de demostración."
        )


def show_workspace_preview() -> None:
    """Render a safe customer-workspace preview using synthetic data only."""
    st.markdown(
        """
        <style>
        .main .block-container {
            width: 100% !important;
            max-width: 100% !important;
            padding: .45rem clamp(1rem, 2vw, 1.5rem) 1.5rem !important;
        }
        [data-testid="stMainBlockContainer"] {
            max-width: 100% !important;
        }
        [data-testid="stVerticalBlock"] { gap: .65rem !important; }
        [data-testid="stHorizontalBlock"] { gap: .8rem !important; }
        [data-testid="stDataFrame"] {
            border: 0 !important;
            border-radius: 9px !important;
            padding: 0 !important;
        }
        [data-testid="stRadio"] [role="radiogroup"] { gap: .35rem !important; }
        h1 { margin: .35rem 0 .15rem !important; font-size: 1.8rem !important; }
        h2, h3 { margin-top: .6rem !important; margin-bottom: .35rem !important; }
        hr { margin: .45rem 0 !important; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div style="padding:9px 13px;border:1px solid #8B6B2B;border-radius:9px;
                    background:rgba(139,107,43,.10);margin-bottom:9px;">
          <div style="font-size:11px;font-weight:850;letter-spacing:1.5px;color:#E8BE69;">
            MODO DEMOSTRACIÓN · SOLO SUPER ADMIN
          </div>
          <div style="font-size:13px;color:#C9D5DF;margin-top:5px;">
            Datos ficticios. No consulta información de clientes ni guarda cambios.
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.title("Vista previa del Workspace")
    st.caption(
        "Explora una demostración de los módulos principales según el rol "
        "asignado. La navegación completa del Workspace real depende de los "
        "permisos efectivos de cada cuenta."
    )

    left, right = st.columns([1, 2], gap="small")
    with left:
        role = st.selectbox(
            "Simular rol",
            list(ROLE_LABELS),
            format_func=lambda value: ROLE_LABELS[value],
            key="pri_workspace_preview_role",
        )
    with right:
        branch = st.selectbox(
            "Sucursal de demostración",
            ["Todas mis sucursales", "Sucursal Santiago", "Sucursal Chitré"],
            key="pri_workspace_preview_branch",
        )

    permissions = preview_permissions(role)
    pages = preview_navigation(role)
    st.markdown(
        f"### {ROLE_LABELS[role]} · Supermercado Demo S.A."
    )
    st.caption(ROLE_DESCRIPTIONS[role])
    st.caption(f"Alcance simulado: {branch}")

    page = st.radio(
        "Sección del Workspace",
        pages,
        horizontal=True,
        key=f"pri_workspace_preview_page_{role}",
    )
    _render_page(page, role, permissions, branch)
