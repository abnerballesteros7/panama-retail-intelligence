"""Streamlit-level role navigation smoke tests for the customer workspace."""
from pathlib import Path
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

from src import workspace


BRANCH = {
    "id": 11,
    "name": "Sucursal de prueba",
    "organization_id": 6,
    "is_active": True,
}
ORGANIZATION = {
    "id": 6,
    "name": "Supermercado de prueba",
    "is_active": True,
}

ROLE_CASES = [
    (
        "owner",
        [
            "sales.read", "inventory.read", "products.read",
            "imports.read", "prices.read", "reports.read",
        ],
        [
            "⌂   Inicio", "↗   Ventas", "▦   Inventario", "▤   Productos", "⇧   Importaciones",
            "◇   Precios", "▥   Reportes", "▣   Organización", "♙   Personal", "✦   Inteligencia", "✧   PRI AI",
        ],
        "Panel de propietario",
        {"6": ["organization.manage", "branches.manage"]},
    ),
    (
        "manager",
        [
            "sales.read", "inventory.read", "products.read",
            "imports.read", "prices.read", "reports.read",
        ],
        [
            "⌂   Inicio", "↗   Ventas", "▦   Inventario", "▤   Productos", "⇧   Importaciones",
            "◇   Precios", "▥   Reportes", "✦   Inteligencia", "✧   PRI AI",
        ],
        "Panel de administración operativa",
        {},
    ),
    (
        "analyst",
        [
            "sales.read", "inventory.read", "products.read",
            "imports.read", "prices.read", "reports.read",
        ],
        [
            "⌂   Inicio", "↗   Ventas", "▦   Inventario", "▤   Productos", "⇧   Importaciones",
            "◇   Precios", "▥   Reportes", "✦   Inteligencia", "✧   PRI AI",
        ],
        "Panel de análisis empresarial",
        {},
    ),
    (
        "employee",
        ["sales.read", "inventory.read", "products.read"],
        ["⌂   Inicio", "↗   Ventas", "▦   Inventario", "▤   Productos", "✦   Inteligencia", "✧   PRI AI"],
        "Panel de operaciones",
        {},
    ),
]


@pytest.mark.parametrize(
    "role,branch_permissions,expected_pages,expected_title,org_permissions",
    ROLE_CASES,
    ids=["owner", "manager", "analyst", "employee"],
)
def test_workspace_role_renders_authorized_navigation(
    monkeypatch,
    role,
    branch_permissions,
    expected_pages,
    expected_title,
    org_permissions,
):
    principal = {
        "platform_role": role,
        "branches": [BRANCH],
        "organizations": [ORGANIZATION],
        "organization_roles": [
            {"organization_id": 6, "role_slug": role},
        ],
        "permissions_by_branch": {"11": branch_permissions},
        "permissions_by_organization": org_permissions,
    }
    monkeypatch.setattr(
        workspace, "get_supabase_client", Mock(return_value=object())
    )
    monkeypatch.setattr(
        workspace, "get_current_principal", Mock(return_value=principal)
    )
    monkeypatch.setattr(
        workspace, "load_organization_modules",
        Mock(return_value={"6": {"retail_core", "pri_intelligence"}}),
    )
    monkeypatch.setattr(
        workspace, "modules_enabled_for_scope",
        Mock(return_value={"retail_core", "pri_intelligence"}),
    )
    monkeypatch.setattr(
        workspace,
        "_load_home_data",
        Mock(return_value={
            "sales_rows": [],
            "product_rows": [],
            "inventory_rows": [],
            "import_rows": [],
        }),
    )

    app = AppTest.from_file(
        str(Path(__file__).parent / "fixtures" / "workspace_role_app.py")
    )
    app.session_state["pri_test_role"] = role
    app.run()

    assert not app.exception
    rendered_markdown = "\\n".join(item.value for item in app.markdown)
    assert expected_title in rendered_markdown
    navigation = [button.label for button in app.sidebar.button]
    assert navigation == expected_pages
    assert len(app.error) == 0

    if role in {"manager", "analyst", "employee"}:
        assert "♙   Personal" not in navigation
        assert "▣   Organización" not in navigation

def test_owner_without_branches_sees_organization_and_personal_tools(monkeypatch):
    principal = {
        "platform_role": "owner",
        "branches": [],
        "organizations": [ORGANIZATION],
        "organization_roles": [
            {"organization_id": 6, "role_slug": "owner"},
        ],
        "permissions_by_branch": {},
        "permissions_by_organization": {
            "6": ["organization.manage", "branches.manage"],
        },
    }
    monkeypatch.setattr(
        workspace, "get_supabase_client", Mock(return_value=object())
    )
    monkeypatch.setattr(
        workspace, "get_current_principal", Mock(return_value=principal)
    )
    monkeypatch.setattr(
        workspace, "load_organization_modules", Mock(return_value={})
    )
    monkeypatch.setattr(
        workspace,
        "modules_enabled_for_scope",
        Mock(return_value={"retail_core", "pri_intelligence"}),
    )

    app = AppTest.from_file(
        str(Path(__file__).parent / "fixtures" / "workspace_role_app.py")
    )
    app.session_state["pri_test_role"] = "owner"
    app.run()

    assert not app.exception
    navigation = [button.label for button in app.sidebar.button]
    assert navigation == [
        "⌂   Inicio",
        "▣   Organización",
        "♙   Personal",
        "✧   PRI AI",
        "↗   Ventas",
        "▦   Inventario",
        "▤   Productos",
        "⇧   Importaciones",
        "◇   Precios",
        "▥   Reportes",
    ]
    assert any(
        "no las necesita" in element.value
        for element in app.info
    )
    assert len(app.error) == 0

