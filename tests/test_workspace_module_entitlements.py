"""Workspace navigation must respect organization module entitlements."""
import unittest

from src.workspace import build_workspace_navigation


class WorkspaceModuleNavigationTests(unittest.TestCase):
    def test_retail_only_organization_does_not_see_foodtrace_or_ai_without_entitlement(self):
        pages = build_workspace_navigation(
            "owner",
            {"11": ["sales.read", "inventory.read", "products.read"]},
            {"6": ["organization.manage"]},
            enabled_modules={"retail_core"},
        )
        self.assertIn("Inventario", pages)
        self.assertIn("Productos", pages)
        self.assertNotIn("PRI AI", pages)
        self.assertNotIn("FoodTrace", pages)

    def test_foodtrace_entitlement_does_not_grant_role_permissions(self):
        pages = build_workspace_navigation(
            "manager",
            {"11": ["inventory.read"]},
            enabled_modules={"retail_core", "foodtrace"},
        )
        self.assertIn("Inventario", pages)
        self.assertNotIn("FoodTrace", pages)

    def test_disabling_retail_core_hides_retail_pages(self):
        pages = build_workspace_navigation(
            "owner",
            {"11": ["sales.read", "inventory.read", "products.read"]},
            {"6": ["organization.manage"]},
            enabled_modules={"pri_intelligence"},
        )
        self.assertEqual(pages, ["Inicio", "Organización", "Personal", "PRI AI"])

    def test_foodtrace_navigation_requires_entitlement_and_inventory_scope(self):
        pages = build_workspace_navigation(
            "owner",
            {"11": ["inventory.read"]},
            {"6": ["organization.manage"]},
            enabled_modules={"retail_core", "foodtrace"},
        )
        self.assertIn("FoodTrace", pages)

    def test_foodtrace_navigation_is_hidden_without_entitlement(self):
        pages = build_workspace_navigation(
            "owner",
            {"11": ["inventory.read"]},
            {"6": ["organization.manage"]},
            enabled_modules={"retail_core"},
        )
        self.assertNotIn("FoodTrace", pages)

    def test_foodtrace_is_hidden_without_branch_inventory_scope(self):
        pages = build_workspace_navigation(
            "owner",
            {},
            {"6": ["organization.manage"]},
            enabled_modules={"retail_core", "foodtrace", "pri_intelligence"},
        )
        self.assertIn("Organización", pages)
        self.assertIn("Personal", pages)
        self.assertNotIn("FoodTrace", pages)

    def test_existing_callers_keep_legacy_navigation_until_entitlements_are_loaded(self):
        pages = build_workspace_navigation(
            "employee",
            {"11": ["sales.read", "inventory.read", "products.read"]},
        )
        self.assertIn("PRI AI", pages)
        self.assertIn("Inventario", pages)


if __name__ == "__main__":
    unittest.main()
