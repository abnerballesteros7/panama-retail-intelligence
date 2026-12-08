"""Offline tests for the role-aware PRI operational workspace."""
import unittest
import warnings
from datetime import date

from unittest.mock import patch

from src.workspace import (
    _load_home_data,
    _permissions_for_organizations,
    _role_for_scope,
    aggregate_sales,
    build_workspace_navigation,
)


class WorkspaceRolePresentationTests(unittest.TestCase):
    def test_single_organization_uses_verified_membership_role(self):
        for role in ("owner", "manager", "analyst", "employee"):
            with self.subTest(role=role):
                principal = {
                    "organizations": [{"id": 6}],
                    "organization_roles": [{
                        "organization_id": 6,
                        "role_slug": role,
                    }],
                }
                self.assertEqual(_role_for_scope(principal), role)
                self.assertEqual(
                    _role_for_scope(
                        principal,
                        [{"id": 11, "organization_id": 6}],
                    ),
                    role,
                )

    def test_platform_employee_role_does_not_override_owner_membership(self):
        principal = {
            "platform_role": "employee",
            "organizations": [{"id": 6}],
            "organization_roles": [{
                "organization_id": 6,
                "role_slug": "owner",
            }],
        }
        self.assertEqual(_role_for_scope(principal), "owner")

    def test_mixed_organization_roles_use_neutral_workspace_label(self):
        principal = {
            "organizations": [{"id": 6}, {"id": 7}],
            "organization_roles": [
                {"organization_id": 6, "role_slug": "owner"},
                {"organization_id": 7, "role_slug": "analyst"},
            ],
        }
        self.assertEqual(_role_for_scope(principal), "workspace")
        self.assertEqual(
            _role_for_scope(
                principal,
                [{"id": 12, "organization_id": 7}],
            ),
            "analyst",
        )

    def test_unverified_or_missing_membership_role_fails_to_neutral_label(self):
        principal = {
            "organizations": [{"id": 6}],
            "organization_roles": [{
                "organization_id": 6,
                "role_slug": "super_admin",
            }],
        }
        self.assertEqual(_role_for_scope(principal), "workspace")


class WorkspaceOrganizationPermissionScopeTests(unittest.TestCase):
    def test_only_selected_organizations_contribute_navigation_permissions(self):
        principal = {
            "permissions_by_organization": {
                "6": ["organization.manage", "branches.manage"],
                "7": ["organization.manage"],
                "8": ["branches.manage"],
            }
        }

        selected = _permissions_for_organizations(principal, [7])

        self.assertEqual(selected, {"7": ["organization.manage"]})
        pages = build_workspace_navigation(
            "analyst",
            {"12": ["sales.read"]},
            selected,
        )
        self.assertIn("Organización", pages)
        self.assertIn("Personal", pages)

    def test_permissions_from_an_unselected_organization_do_not_leak(self):
        principal = {
            "permissions_by_organization": {
                "6": ["organization.manage"],
                "7": ["branches.manage"],
            }
        }

        selected = _permissions_for_organizations(principal, [7])

        self.assertEqual(selected, {"7": ["branches.manage"]})
        pages = build_workspace_navigation(
            "manager",
            {"12": ["sales.read"]},
            selected,
        )
        self.assertNotIn("Organización", pages)
        self.assertNotIn("Personal", pages)

    def test_empty_or_malformed_organization_permissions_fail_closed(self):
        principal = {
            "permissions_by_organization": {
                "6": ["organization.manage"],
                "7": "organization.manage",
                "8": None,
            }
        }

        self.assertEqual(_permissions_for_organizations(principal, []), {})
        self.assertEqual(_permissions_for_organizations(principal, [7, 8]), {})


class WorkspaceNavigationTests(unittest.TestCase):
    def test_employee_navigation_uses_only_branch_permissions(self):
        pages = build_workspace_navigation(
            "employee",
            {"11": ["sales.read", "inventory.read", "products.read"]},
        )
        self.assertEqual(
            pages,
            ["Inicio", "Ventas", "Inventario", "Productos", "Inteligencia", "PRI AI"],
        )
        self.assertNotIn("Organización", pages)
        self.assertNotIn("Importaciones", pages)
        self.assertNotIn("Precios", pages)
        self.assertNotIn("Reportes", pages)

    def test_analyst_navigation_includes_its_read_permissions(self):
        pages = build_workspace_navigation(
            "analyst",
            {"11": [
                "sales.read", "inventory.read", "products.read",
                "imports.read", "prices.read", "reports.read",
            ]},
        )
        self.assertEqual(
            pages,
            [
                "Inicio", "Ventas", "Inventario", "Productos",
                "Importaciones", "Precios", "Reportes", "Inteligencia", "PRI AI",
            ],
        )
        self.assertNotIn("Organización", pages)

    def test_manager_navigation_exposes_only_configured_read_pages(self):
        pages = build_workspace_navigation(
            "manager",
            {"11": [
                "sales.read", "inventory.read", "products.read",
                "imports.read", "prices.read", "reports.read",
                "products.update", "sales.update",
            ]},
        )
        self.assertIn("Ventas", pages)
        self.assertIn("Productos", pages)
        self.assertIn("Importaciones", pages)
        self.assertNotIn("Organización", pages)
        self.assertNotIn("Usuarios", pages)

    def test_owner_organization_page_requires_organization_permission(self):
        pages = build_workspace_navigation(
            "owner",
            {"11": ["products.read", "reports.read"]},
            {"6": ["organization.manage", "branches.manage"]},
        )
        self.assertIn("Organización", pages)
        self.assertIn("Productos", pages)
        self.assertIn("Reportes", pages)
        self.assertNotIn("Usuarios", pages)
        self.assertIn("Personal", pages)

    def test_owner_with_evidence_permissions_sees_evidence_page(self):
        pages = build_workspace_navigation(
            "owner",
            {"11": ["products.read", "operational_evidence.read"]},
            {"6": ["branches.manage"]},
        )
        self.assertIn("Evidencia operativa", pages)
        self.assertNotIn("Organización", pages)
        self.assertNotIn("Personal", pages)

    def test_manager_with_submit_permission_sees_evidence_page(self):
        pages = build_workspace_navigation(
            "manager",
            {"11": ["sales.read", "operational_evidence.read", "operational_evidence.submit"]},
        )
        self.assertIn("Evidencia operativa", pages)
        self.assertNotIn("Organización", pages)

    def test_analyst_with_read_permission_sees_evidence_page(self):
        pages = build_workspace_navigation(
            "analyst",
            {"11": ["reports.read", "operational_evidence.read"]},
        )
        self.assertIn("Evidencia operativa", pages)

    def test_operational_intelligence_uses_existing_read_permissions(self):
        evaluation_access = build_workspace_navigation(
            "analyst",
            {"11": ["reports.read", "intelligence.evaluations.read"]},
        )
        sales_access = build_workspace_navigation(
            "employee",
            {"11": ["sales.read", "reports.read"]},
        )
        no_data_access = build_workspace_navigation(
            "employee",
            {"11": ["reports.read"]},
        )
        self.assertIn("Inteligencia", evaluation_access)
        self.assertIn("Inteligencia", sales_access)
        self.assertNotIn("Inteligencia", no_data_access)

    def test_evaluation_permission_does_not_leak_between_selected_branches(self):
        branch_a = build_workspace_navigation(
            "analyst",
            {"11": ["intelligence.evaluations.read"]},
        )
        branch_b = build_workspace_navigation(
            "analyst",
            {"12": ["reports.read"]},
        )
        self.assertIn("Inteligencia", branch_a)
        self.assertNotIn("Inteligencia", branch_b)

    def test_branch_management_alone_does_not_grant_evidence_page(self):
        pages = build_workspace_navigation(
            "owner",
            {"11": ["products.read"]},
            {"6": ["branches.manage"]},
        )
        self.assertNotIn("Evidencia operativa", pages)
        self.assertNotIn("Organización", pages)
        self.assertNotIn("Personal", pages)

    def test_navigation_does_not_leak_permissions_between_selected_branches(self):
        branch_a_pages = build_workspace_navigation(
            "manager",
            {"11": ["sales.read"]},
        )
        branch_b_pages = build_workspace_navigation(
            "manager",
            {"12": ["inventory.read"]},
        )
        self.assertIn("Ventas", branch_a_pages)
        self.assertNotIn("Inventario", branch_a_pages)
        self.assertIn("Inventario", branch_b_pages)
        self.assertNotIn("Ventas", branch_b_pages)


class WorkspaceHomeDataLoadingTests(unittest.TestCase):
    def test_non_home_pages_do_not_fetch_dashboard_data(self):
        with patch("src.workspace._query_rows") as query_rows:
            data = _load_home_data(
                object(),
                [11],
                {
                    "sales.read", "products.read", "inventory.read",
                    "imports.read", "prices.read",
                },
                date(2026, 12, 1),
                date(2026, 12, 2),
                page="Productos",
            )

        self.assertEqual(
            data,
            {
                "sales_rows": [],
                "product_rows": [],
                "inventory_rows": [],
                "import_rows": [],
            },
        )
        query_rows.assert_not_called()

    def test_home_with_sales_only_permission_fetches_only_sales(self):
        with patch("src.workspace._query_rows", return_value=[]) as query_rows:
            data = _load_home_data(
                object(),
                [11, 12],
                {"sales.read"},
                date(2026, 12, 1),
                date(2026, 12, 2),
                page="Inicio",
            )

        query_rows.assert_called_once()
        call = query_rows.call_args
        self.assertEqual(call.args[1], "daily_sales")
        self.assertEqual(call.args[3], [11, 12])
        self.assertEqual(call.kwargs["start_date"], date(2026, 12, 1))
        self.assertEqual(call.kwargs["end_date"], date(2026, 12, 2))
        self.assertEqual(data["sales_rows"], [])

    def test_home_without_read_permissions_performs_no_queries(self):
        with patch("src.workspace._query_rows") as query_rows:
            data = _load_home_data(
                object(),
                [11],
                set(),
                date(2026, 12, 1),
                date(2026, 12, 2),
                page="Inicio",
            )

        query_rows.assert_not_called()
        self.assertTrue(all(not rows for rows in data.values()))

    def test_home_fetches_only_data_used_by_home_kpis(self):
        with patch("src.workspace._query_rows", return_value=[]) as query_rows:
            data = _load_home_data(
                object(),
                [11],
                {
                    "sales.read", "products.read", "inventory.read",
                    "imports.read", "prices.read",
                },
                date(2026, 12, 1),
                date(2026, 12, 2),
                page="Inicio",
            )

        queried_tables = [call.args[1] for call in query_rows.call_args_list]
        self.assertEqual(
            queried_tables,
            ["daily_sales", "products", "inventory", "csv_imports"],
        )
        self.assertNotIn("price_history", queried_tables)
        self.assertEqual(data["sales_rows"], [])
        self.assertEqual(data["product_rows"], [])
        self.assertEqual(data["inventory_rows"], [])
        self.assertEqual(data["import_rows"], [])


class WorkspaceSalesAggregationTests(unittest.TestCase):
    def test_sales_aggregation_preserves_dates_and_totals(self):
        result = aggregate_sales([
            {
                "sale_date": "2026-11-29",
                "quantity_sold": "2",
                "total_amount": "5.50",
            },
            {
                "sale_date": "2026-11-29",
                "quantity_sold": "3",
                "total_amount": "7.25",
            },
            {
                "sale_date": "2026-11-30",
                "quantity_sold": "1",
                "total_amount": "4.00",
            },
        ])
        self.assertEqual(
            result["Fecha"].tolist(),
            ["2026-11-29", "2026-11-30"],
        )
        self.assertEqual(result["Ingresos"].tolist(), [12.75, 4.0])
        self.assertEqual(result["Unidades"].tolist(), [5, 1])

    def test_sales_aggregation_emits_no_future_warning(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error", FutureWarning)
            result = aggregate_sales([{
                "sale_date": "2026-11-29",
                "quantity_sold": 2,
                "total_amount": 5.50,
            }])
        self.assertEqual(result.loc[0, "Fecha"], "2026-11-29")

    def test_empty_sales_returns_stable_columns(self):
        result = aggregate_sales([])
        self.assertEqual(
            result.columns.tolist(),
            ["Fecha", "Ingresos", "Unidades"],
        )
        self.assertTrue(result.empty)

    def test_invalid_sales_shape_is_rejected(self):
        with self.assertRaises(ValueError):
            aggregate_sales([{"sale_date": "2026-11-29"}])

    def test_invalid_rows_are_discarded_without_corrupting_totals(self):
        result = aggregate_sales([
            {
                "sale_date": "2026-11-29",
                "quantity_sold": "2",
                "total_amount": "5.50",
            },
            {
                "sale_date": "not-a-date",
                "quantity_sold": "100",
                "total_amount": "1000",
            },
            {
                "sale_date": "2026-11-29",
                "quantity_sold": "bad",
                "total_amount": "10",
            },
        ])
        self.assertEqual(len(result), 1)
        self.assertEqual(result.loc[0, "Ingresos"], 5.50)
        self.assertEqual(result.loc[0, "Unidades"], 2)


if __name__ == "__main__":
    unittest.main()
