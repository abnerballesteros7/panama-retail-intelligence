"""Permission-aware operational workspace for PRI organizations.

All business queries and mutations use the authenticated Supabase client.
PostgreSQL RLS remains the final authorization boundary. This module never
uses the service-role client.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd
import streamlit as st

from src.pri_ai_core.security import (
    AuthorizationError,
    get_current_principal,
)
from src.db_pagination import PaginationLimitExceeded, fetch_all_pages
from src.supabase_client import get_supabase_client


ROLE_TITLES = {
    "owner": "Panel de propietario",
    "manager": "Panel de administración operativa",
    "analyst": "Panel de análisis empresarial",
    "employee": "Panel de operaciones",
    "workspace": "Espacio de trabajo de organización",
}

ROLE_DESCRIPTIONS = {
    "owner": "Una visión consolidada de tu organización y sus sucursales autorizadas.",
    "manager": "Supervisa la operación diaria de las sucursales que tienes asignadas.",
    "analyst": "Explora el rendimiento comercial y los indicadores disponibles.",
    "employee": "Consulta la información operativa disponible para tu sucursal.",
    "workspace": "Consulta la información y las herramientas autorizadas para tus organizaciones.",
}

PAGE_PERMISSIONS = {
    "Ventas": "sales.read",
    "Inventario": "inventory.read",
    "Productos": "products.read",
    "Importaciones": "imports.read",
    "Precios": "prices.read",
    "Reportes": "reports.read",
}


def build_workspace_navigation(
    role: str,
    permissions_by_branch: dict[str, list[str]],
    permissions_by_organization: dict[str, list[str]] | None = None,
) -> list[str]:
    """Build navigation only from permissions resolved by the Security Engine."""
    available = {
        permission
        for values in permissions_by_branch.values()
        if isinstance(values, (list, tuple, set))
        for permission in values
        if isinstance(permission, str)
    }
    organization_permissions = {
        permission
        for values in (permissions_by_organization or {}).values()
        if isinstance(values, (list, tuple, set))
        for permission in values
        if isinstance(permission, str)
    }
    pages = ["Inicio"]
    pages.extend(
        page
        for page, permission in PAGE_PERMISSIONS.items()
        if permission in available
    )
    if "organization.manage" in organization_permissions:
        pages.extend(["Organización", "Personal"])
    evidence_permissions = {
        "operational_evidence.read",
        "operational_evidence.submit",
        "operational_evidence.review",
    }
    if available.intersection(evidence_permissions):
        pages.append("Evidencia operativa")
    if "intelligence.evaluations.read" in available:
        pages.append("Inteligencia")
    pages.append("PRI AI")
    return pages


def aggregate_sales(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Normalize daily sales rows and aggregate revenue/units by date."""
    if not rows:
        return pd.DataFrame(columns=["Fecha", "Ingresos", "Unidades"])
    frame = pd.DataFrame(rows)
    required = {"sale_date", "quantity_sold", "total_amount"}
    if not required.issubset(frame.columns):
        raise ValueError("La consulta de ventas devolvió columnas incompletas.")
    frame["sale_date"] = pd.to_datetime(frame["sale_date"], errors="coerce")
    frame["quantity_sold"] = pd.to_numeric(
        frame["quantity_sold"], errors="coerce"
    )
    frame["total_amount"] = pd.to_numeric(
        frame["total_amount"], errors="coerce"
    )
    frame = frame.dropna(subset=["sale_date", "quantity_sold", "total_amount"])
    if frame.empty:
        return pd.DataFrame(columns=["Fecha", "Ingresos", "Unidades"])
    frame = frame.assign(Fecha=frame["sale_date"].dt.date)
    result = frame.groupby("Fecha", as_index=False).agg(
        Ingresos=("total_amount", "sum"),
        Unidades=("quantity_sold", "sum"),
    )
    result["Fecha"] = result["Fecha"].astype(str)
    return result[["Fecha", "Ingresos", "Unidades"]].sort_values("Fecha")


def _query_rows(supabase, table: str, columns: str, branch_ids: list[int],
                *, start_date: date | None = None,
                end_date: date | None = None,
                order_column: str | None = None) -> list[dict]:
    """Read only authorized rows through the caller's authenticated client."""
    if not branch_ids:
        return []
    query = (
        supabase.table(table)
        .select(columns)
        .in_("supermarket_id", branch_ids)
    )
    if start_date is not None:
        query = query.gte("sale_date", start_date.isoformat())
    if end_date is not None:
        query = query.lte("sale_date", end_date.isoformat())
    if order_column:
        query = query.order(order_column, desc=True)
    return fetch_all_pages(query, page_size=1000)


def _role_for_scope(
    principal: dict,
    selected_branches: list[dict] | None = None,
) -> str:
    """Resolve the organization role for the currently visible workspace scope.

    The profile role is a platform identity (usually employee for tenant
    accounts). Organization roles must come from verified active memberships.
    When the selected scope spans organizations with different roles, use a
    neutral workspace label instead of displaying a misleading single role.
    """
    if selected_branches is None:
        organization_ids = {
            item.get("id")
            for item in principal.get("organizations", [])
            if isinstance(item, dict)
        }
    else:
        organization_ids = {
            item.get("organization_id")
            for item in selected_branches
            if isinstance(item, dict)
        }

    role_slugs = {
        item.get("role_slug")
        for item in principal.get("organization_roles", [])
        if isinstance(item, dict)
        and item.get("organization_id") in organization_ids
        and item.get("role_slug") in {"owner", "manager", "analyst", "employee"}
    }
    return next(iter(role_slugs)) if len(role_slugs) == 1 else "workspace"


def _permissions_for_organizations(
    principal: dict, organization_ids: list[int]
) -> dict[str, list[str]]:
    """Return organization permissions only for the currently selected scope."""
    mapping = principal.get("permissions_by_organization", {})
    return {
        str(organization_id): list(mapping.get(str(organization_id), []))
        for organization_id in organization_ids
        if isinstance(mapping.get(str(organization_id), []), (list, tuple, set))
    }


def _permissions_for_branches(principal: dict, branch_ids: list[int]) -> set[str]:
    result: set[str] = set()
    mapping = principal.get("permissions_by_branch", {})
    for branch_id in branch_ids:
        values = mapping.get(str(branch_id), [])
        if isinstance(values, (list, tuple, set)):
            result.update(str(value) for value in values)
    return result


def _money(value: float) -> str:
    return f"$ {value:,.2f}"


def _render_header(role: str, organization_names: list[str]) -> None:
    st.markdown(
        """
        <style>
        :root {
            --pri-bg: #080F1B;
            --pri-surface: #101D2D;
            --pri-border: #21364B;
            --pri-text: #EDF5FA;
            --pri-muted: #8CA2B7;
            --pri-teal: #35D0BC;
        }
        .stApp { background: var(--pri-bg); color: var(--pri-text); }
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #0A1422 0%, #0B1727 100%);
            border-right: 1px solid var(--pri-border);
        }
        .main .block-container {
            max-width: 1600px;
            padding: 2rem 2.5rem 3rem;
        }
        .pri-eyebrow {
            color: var(--pri-teal);
            font-size: .72rem;
            font-weight: 850;
            letter-spacing: .18em;
            text-transform: uppercase;
            margin-bottom: .55rem;
        }
        .pri-workspace-title {
            color: var(--pri-text);
            font-size: clamp(1.9rem, 3vw, 2.6rem);
            font-weight: 820;
            letter-spacing: -.05em;
            line-height: 1.1;
            margin: 0;
        }
        .pri-workspace-subtitle {
            color: var(--pri-muted);
            margin-top: .65rem;
            margin-bottom: 1.2rem;
        }
        [data-testid="stVerticalBlockBorderWrapper"] {
            background: var(--pri-surface);
            border: 1px solid var(--pri-border);
            border-radius: 14px;
        }
        [data-testid="stDataFrame"] {
            border: 1px solid var(--pri-border);
            border-radius: 12px;
            overflow: hidden;
        }
        [data-testid="stButton"] button,
        [data-testid="stDownloadButton"] button {
            border-radius: 10px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="pri-eyebrow">PANAMA RETAIL INTELLIGENCE · {role.upper()}</div>'
        f'<div class="pri-workspace-title">{ROLE_TITLES[role]}</div>'
        f'<div class="pri-workspace-subtitle">{ROLE_DESCRIPTIONS[role]}</div>',
        unsafe_allow_html=True,
    )
    if organization_names:
        st.caption("Organización: " + " · ".join(organization_names))


def _render_kpis(
    branch_ids: list[int],
    permissions: set[str],
    sales_rows: list[dict],
    product_rows: list[dict],
    inventory_rows: list[dict],
    import_rows: list[dict],
    *,
    role: str = "",
) -> None:
    revenue = sum(float(row.get("total_amount") or 0) for row in sales_rows)
    units = sum(float(row.get("quantity_sold") or 0) for row in sales_rows)
    low_stock = sum(
        float(row.get("stock_quantity") or 0)
        <= float(row.get("minimum_stock") or 0)
        for row in inventory_rows
    )

    metrics = []
    if "sales.read" in permissions:
        metrics.extend([
            ("INGRESOS DEL PERÍODO", _money(revenue), f"{len(sales_rows):,} registros", "💰", "#35D0BC"),
            ("UNIDADES VENDIDAS", f"{units:,.0f}", "Unidades registradas", "🛒", "#65A9FF"),
        ])
    if "products.read" in permissions:
        metrics.append(("PRODUCTOS", f"{len(product_rows):,}", "Catálogo visible", "📦", "#B39BFF"))
    if "inventory.read" in permissions:
        metrics.append(("ALERTAS DE STOCK", f"{low_stock:,}", "En o por debajo del mínimo", "⚠️", "#F2B75B"))
    if "imports.read" in permissions:
        pending = sum(row.get("status") in {"pending", "processing"} for row in import_rows)
        metrics.append(("IMPORTACIONES", f"{len(import_rows):,}", f"{pending:,} pendientes", "📥", "#62D6E8"))

    if not metrics:
        st.info("Tu rol todavía no tiene indicadores de consulta asignados.")
        return

    section_titles = {
        "owner": ("Resumen ejecutivo", "Indicadores clave de las sucursales dentro de tu alcance"),
        "manager": ("Resumen operativo", "Indicadores de la operación de tus sucursales asignadas"),
        "analyst": ("Resumen analítico", "Indicadores disponibles para explorar el rendimiento comercial"),
        "employee": ("Resumen de operaciones", "Información operativa disponible para tu sucursal"),
        "workspace": ("Resumen del espacio de trabajo", "Indicadores disponibles según tus permisos"),
    }
    section_title, section_description = section_titles.get(
        role, section_titles["workspace"]
    )
    st.markdown(
        f"""
        <style>
        .pri-dashboard-section {{ margin: .4rem 0 1rem; }}
        .pri-dashboard-section h3 {{ margin: 0; color: #EDF5FA; font-size: 1.22rem; font-weight: 760; letter-spacing: -.025em; }}
        .pri-dashboard-section p {{ margin: .25rem 0 0; color: #8CA2B7; font-size: .88rem; }}
        .pri-dashboard-grid {{ display: grid; grid-template-columns: repeat(auto-fit,minmax(205px,1fr)); gap: 14px; margin: 1rem 0 1.4rem; }}
        .pri-dashboard-card {{ position: relative; overflow: hidden; min-height: 142px; padding: 17px 18px; border: 1px solid #263C52; border-radius: 16px; background: linear-gradient(145deg,#14263A 0%,#0E1B2B 100%); box-shadow: 0 8px 24px rgba(0,0,0,.13); }}
        .pri-dashboard-card:after {{ content: ''; position: absolute; width: 110px; height: 110px; border-radius: 50%; right: -42px; top: -48px; background: var(--glow); opacity: .10; pointer-events:none; }}
        .pri-dashboard-card-top {{ position:relative; z-index:1; display:flex; align-items:center; gap:10px; color:#AFC1D1; font-size:.72rem; font-weight:800; letter-spacing:.075em; text-transform:uppercase; }}
        .pri-dashboard-icon {{ display:grid; place-items:center; flex:0 0 36px; width:36px; height:36px; border-radius:11px; color:var(--glow); background:rgba(255,255,255,.07); font-size:1.2rem; }}
        .pri-dashboard-value {{ position:relative; z-index:1; margin-top:15px; color:#F4F8FC; font-size:clamp(1.45rem,2.3vw,1.9rem); font-weight:820; letter-spacing:-.045em; line-height:1.1; overflow-wrap:anywhere; }}
        .pri-dashboard-detail {{ position:relative; z-index:1; margin-top:6px; color:#8198AE; font-size:.78rem; }}
        @media(max-width:640px){{ .pri-dashboard-grid{{grid-template-columns:repeat(2,minmax(0,1fr));gap:9px;}} .pri-dashboard-card{{padding:13px;min-height:132px;}} .pri-dashboard-card-top{{font-size:.62rem;}} }}
        </style>
        <div class="pri-dashboard-section">
          <h3>{section_title}</h3>
          <p>{section_description}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    cards = []
    for label, value, detail, icon, color in metrics:
        cards.append(
            f'<div class="pri-dashboard-card" style="--glow:{color}">'
            f'<div class="pri-dashboard-card-top"><span class="pri-dashboard-icon">{icon}</span>{label}</div>'
            f'<div class="pri-dashboard-value">{value}</div>'
            f'<div class="pri-dashboard-detail">{detail}</div></div>'
        )
    st.markdown(
        '<div class="pri-dashboard-grid">' + "".join(cards) + '</div>',
        unsafe_allow_html=True,
    )

def _render_sales(sales_rows: list[dict]) -> None:
    st.markdown(
        '<div class="pri-owner-section"><h3>↗ Rendimiento de ventas</h3>'
        '<p>Comportamiento de los ingresos durante el período seleccionado</p></div>',
        unsafe_allow_html=True,
    )
    if not sales_rows:
        st.info(
            "Todavía no hay ventas diarias cargadas para el alcance seleccionado. "
            "Cuando se complete una importación válida, aquí aparecerán los indicadores."
        )
        return
    frame = aggregate_sales(sales_rows)
    total_revenue = float(frame["Ingresos"].sum()) if not frame.empty else 0
    total_units = float(frame["Unidades"].sum()) if not frame.empty else 0
    a, b = st.columns(2)
    a.metric("Ingresos", _money(total_revenue))
    b.metric("Unidades", f"{total_units:,.0f}")
    if not frame.empty:
        st.line_chart(frame.set_index("Fecha")[["Ingresos"]], use_container_width=True)
        st.dataframe(frame, use_container_width=True, hide_index=True)


def _render_inventory(inventory_rows: list[dict]) -> None:
    st.subheader("Inventario y niveles de reposición")
    if not inventory_rows:
        st.info("No hay registros de inventario para las sucursales seleccionadas.")
        return
    frame = pd.DataFrame(inventory_rows)
    frame["stock_quantity"] = pd.to_numeric(frame["stock_quantity"], errors="coerce")
    frame["minimum_stock"] = pd.to_numeric(frame["minimum_stock"], errors="coerce")
    frame["Estado"] = frame.apply(
        lambda row: "Reponer"
        if pd.notna(row["stock_quantity"])
        and pd.notna(row["minimum_stock"])
        and row["stock_quantity"] <= row["minimum_stock"]
        else "Disponible",
        axis=1,
    )
    st.metric("Productos en alerta", int((frame["Estado"] == "Reponer").sum()))
    st.dataframe(frame, use_container_width=True, hide_index=True)


def _render_products(product_rows: list[dict]) -> None:
    st.subheader("Catálogo de productos")
    if not product_rows:
        st.info("El catálogo todavía no tiene productos para este alcance.")
        return
    st.dataframe(pd.DataFrame(product_rows), use_container_width=True, hide_index=True)


def _load_home_data(
    supabase,
    branch_ids: list[int],
    permissions: set[str],
    start_date: date,
    end_date: date,
    *,
    page: str,
) -> dict[str, list[dict]]:
    """Load dashboard KPIs only on Inicio, avoiding duplicate page queries."""
    data = {
        "sales_rows": [],
        "product_rows": [],
        "inventory_rows": [],
        "import_rows": [],
    }
    if page != "Inicio":
        return data

    if "sales.read" in permissions:
        data["sales_rows"] = _query_rows(
            supabase, "daily_sales",
            "sale_date, quantity_sold, total_amount, supermarket_id",
            branch_ids, start_date=start_date, end_date=end_date,
            order_column="sale_date",
        )
    if "products.read" in permissions:
        data["product_rows"] = _query_rows(
            supabase, "products",
            "name, sku, brand, category, is_active, supermarket_id",
            branch_ids, order_column="name",
        )
    if "inventory.read" in permissions:
        data["inventory_rows"] = _query_rows(
            supabase, "inventory",
            "product_id, stock_quantity, minimum_stock, updated_at, supermarket_id",
            branch_ids, order_column="updated_at",
        )
    if "imports.read" in permissions:
        data["import_rows"] = _query_rows(
            supabase, "csv_imports",
            "file_name, import_type, status, rows_processed, rows_failed, created_at, supermarket_id",
            branch_ids, order_column="created_at",
        )
    return data


def _render_workspace_navigation(pages: list[str], *, key: str) -> str:
    """Render a compact icon navigation without Streamlit's default radio dots."""
    icons = {
        "Inicio": "⌂",
        "Ventas": "↗",
        "Inventario": "▦",
        "Productos": "◇",
        "Importaciones": "⇧",
        "Precios": "$",
        "Reportes": "▤",
        "Organización": "▣",
        "Personal": "♙",
        "Evidencia operativa": "◈",
        "Inteligencia": "✧",
        "PRI AI": "✳",
    }
    st.markdown(
        """
        <style>
        [data-testid="stSidebar"] [data-testid="stRadio"] {
            padding-top: .25rem;
        }
        [data-testid="stSidebar"] [data-testid="stRadio"] > label {
            display: none;
        }
        [data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] {
            gap: .32rem;
        }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"] {
            display: flex;
            align-items: center;
            width: 100%;
            min-height: 42px;
            box-sizing: border-box;
            padding: .62rem .8rem;
            margin: 0;
            border: 1px solid transparent;
            border-radius: 10px;
            background: transparent;
            color: #AFC1D1;
            transition: background .16s ease, border-color .16s ease, color .16s ease;
            cursor: pointer;
        }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"] > div:first-of-type {
            display: none !important;
        }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]::before {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 1.35rem;
            margin-right: .7rem;
            color: #79A99F;
            font-size: 1rem;
            font-weight: 700;
        }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]:nth-of-type(1)::before { content: "⌂"; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]:nth-of-type(2)::before { content: "↗"; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]:nth-of-type(3)::before { content: "▦"; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]:nth-of-type(4)::before { content: "◇"; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]:nth-of-type(5)::before { content: "⇧"; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]:nth-of-type(6)::before { content: "$"; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]:nth-of-type(7)::before { content: "▤"; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]:nth-of-type(8)::before { content: "▣"; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]:nth-of-type(9)::before { content: "♙"; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]:nth-of-type(10)::before { content: "◈"; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]:nth-of-type(11)::before { content: "✧"; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]:nth-of-type(12)::before { content: "✳"; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"] p {
            color: inherit;
            font-size: .91rem;
            font-weight: 560;
            margin: 0;
        }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]:hover {
            background: rgba(85,197,180,.08);
            color: #EAF7F5;
        }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) {
            background: rgba(85,197,180,.13);
            border-color: rgba(85,197,180,.28);
            color: #65D8C6;
            box-shadow: inset 3px 0 0 #55C5B4;
        }
        [data-testid="stSidebar"] [data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) p {
            color: #65D8C6;
            font-weight: 740;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    return st.sidebar.radio(
        "Navegación",
        pages,
        key=key,
        label_visibility="collapsed",
    )


def show_workspace(role: str) -> None:
    """Render the authenticated, permission-aware customer workspace."""
    role = str(role or "").strip().lower()
    if role not in ROLE_TITLES:
        st.error("No se pudo identificar el rol operativo de tu cuenta.")
        st.stop()

    try:
        supabase = get_supabase_client()
        principal = get_current_principal(supabase)
    except AuthorizationError as error:
        st.error(str(error))
        st.stop()
    except Exception:
        st.error("No se pudo cargar el espacio de trabajo. Intenta nuevamente.")
        st.stop()

    if principal.get("platform_role") != role:
        st.error("El rol de la sesión no coincide con la autorización actual.")
        st.stop()

    branches = [
        item for item in principal.get("branches", [])
        if isinstance(item, dict)
        and item.get("id") is not None
        and item.get("is_active") is True
    ]
    organizations = [
        item for item in principal.get("organizations", [])
        if isinstance(item, dict) and item.get("is_active") is True
    ]
    organization_names = [str(item.get("name")) for item in organizations if item.get("name")]
    branch_by_label = {
        f"{item.get('name') or 'Sucursal'} · #{item['id']}": item
        for item in branches
    }

    st.sidebar.caption("PRI WORKSPACE")

    if not branches:
        workspace_role = _role_for_scope(principal)
        st.sidebar.caption(
            f"Rol en la organización: {ROLE_TITLES[workspace_role].replace('Panel de ', '')}"
        )
        _render_header(workspace_role, organization_names)
        st.info(
            "Tu cuenta está activa, pero todavía no tiene sucursales activas "
            "visibles para la operación. Contacta al Super Admin."
        )
        page = _render_workspace_navigation(
            ["Inicio", "PRI AI"],
            key=f"pri_workspace_nav_{role}_empty",
        )
        if page == "PRI AI":
            from src.pri_ai import mostrar_pri_ai
            mostrar_pri_ai()
        return

    all_label = "Todas mis sucursales"
    options = [all_label] + list(branch_by_label)
    selected_label = st.sidebar.selectbox(
        "Alcance de sucursales",
        options,
        key=f"pri_workspace_branch_{role}",
    )
    if selected_label == all_label:
        selected_branches = branches
    else:
        selected_branches = [branch_by_label[selected_label]]
    workspace_role = _role_for_scope(principal, selected_branches)
    st.sidebar.caption(
        f"Rol en la organización: {ROLE_TITLES[workspace_role].replace('Panel de ', '')}"
    )
    branch_ids = [int(item["id"]) for item in selected_branches]
    permissions = _permissions_for_branches(principal, branch_ids)
    selected_organization_ids = sorted({
        int(item["organization_id"])
        for item in selected_branches
        if item.get("organization_id") is not None
    })
    pages = build_workspace_navigation(
        role,
        {str(branch_id): sorted(_permissions_for_branches(
            principal, [branch_id]
        )) for branch_id in branch_ids},
        _permissions_for_organizations(principal, selected_organization_ids),
    )

    page = _render_workspace_navigation(
        pages,
        key=f"pri_workspace_navigation_{role}",
    )

    _render_header(workspace_role, organization_names)
    selected_names = [str(item.get("name") or f"Sucursal {item['id']}") for item in selected_branches]
    st.caption("Alcance: " + " · ".join(selected_names))

    if page == "PRI AI":
        from src.pri_ai import mostrar_pri_ai
        mostrar_pri_ai()
        return
    if page == "Inteligencia":
        from src.forecast_evaluations import render_forecast_evaluations_page
        render_forecast_evaluations_page(
            supabase,
            principal,
            selected_branches,
        )
        return

    start_date = date.today() - timedelta(days=29)
    end_date = date.today()
    if "sales.read" in permissions and page == "Inicio":
        selected_range = st.date_input(
            "Período de análisis",
            value=(start_date, end_date),
            key=f"pri_workspace_dates_{role}",
            format="DD/MM/YYYY",
        )
        if isinstance(selected_range, (tuple, list)) and len(selected_range) == 2:
            start_date, end_date = selected_range
        elif isinstance(selected_range, (tuple, list)) and len(selected_range) == 1:
            start_date = end_date = selected_range[0]
        if start_date > end_date:
            st.warning("La fecha inicial no puede ser posterior a la fecha final.")
            return

    try:
        home_data = _load_home_data(
            supabase,
            branch_ids,
            permissions,
            start_date,
            end_date,
            page=page,
        )
    except PaginationLimitExceeded as error:
        st.warning(
            "El volumen de datos supera el límite seguro de esta consulta. "
            "No se mostrarán indicadores parciales. " + str(error)
        )
        return
    except Exception:
        st.error(
            "No se pudieron consultar algunos indicadores. "
            "La sesión no obtuvo datos fuera de sus permisos."
        )
        return

    sales_rows = home_data["sales_rows"]
    product_rows = home_data["product_rows"]
    inventory_rows = home_data["inventory_rows"]
    import_rows = home_data["import_rows"]

    if page == "Inicio":
        _render_kpis(
            branch_ids, permissions, sales_rows, product_rows,
            inventory_rows, import_rows,
            role=role,
        )
        st.divider()
        if "sales.read" in permissions:
            _render_sales(sales_rows)
        elif "inventory.read" in permissions:
            _render_inventory(inventory_rows)
        elif "products.read" in permissions:
            _render_products(product_rows)
        if role == "employee":
            st.caption(
                "Tu espacio muestra exclusivamente información disponible "
                "para las sucursales asignadas a tu cuenta."
            )
    elif page == "Ventas":
        from src.reports import render_sales_page
        render_sales_page(supabase, principal, selected_branches)
    elif page == "Inventario":
        from src.inventory import render_inventory_page
        render_inventory_page(supabase, principal, selected_branches)
    elif page == "Productos":
        from src.products import render_products_page
        render_products_page(supabase, principal, selected_branches)
    elif page == "Importaciones":
        from src.imports import render_imports_page
        render_imports_page(supabase, principal, selected_branches)
    elif page == "Precios":
        from src.prices import render_prices_page
        render_prices_page(supabase, principal, selected_branches)
    elif page == "Reportes":
        from src.reports import render_reports_page
        render_reports_page(supabase, principal, selected_branches)
    elif page == "Organización":
        from src.organization import render_organization_page
        render_organization_page(supabase, principal)
    elif page == "Personal":
        from src.user_access_requests import render_owner_access_requests
        render_owner_access_requests(supabase, principal)
    elif page == "Evidencia operativa":
        from src.operational_evidence import render_operational_evidence_page
        render_operational_evidence_page(supabase, principal)