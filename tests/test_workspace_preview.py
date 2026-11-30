"""Tests for the isolated, read-only Super Admin workspace preview."""
import unittest

from src.workspace_preview import preview_navigation, preview_permissions


class WorkspacePreviewTests(unittest.TestCase):
    def test_owner_can_preview_organization_and_all_read_sections(self):
        pages = preview_navigation("owner")
        self.assertEqual(
            pages,
            [
                "Inicio", "Ventas", "Inventario", "Productos",
                "Importaciones", "Precios", "Reportes",
                "Organización", "PRI AI",
            ],
        )
        self.assertIn("organization.manage", preview_permissions("owner"))

    def test_manager_gets_operational_sections_but_not_organization_admin(self):
        pages = preview_navigation("manager")
        self.assertIn("Productos", pages)
        self.assertIn("Inventario", pages)
        self.assertIn("Importaciones", pages)
        self.assertNotIn("Organización", pages)

    def test_analyst_gets_read_sections_without_organization_admin(self):
        pages = preview_navigation("analyst")
        self.assertIn("Reportes", pages)
        self.assertIn("Precios", pages)
        self.assertNotIn("Organización", pages)

    def test_employee_gets_limited_operational_sections(self):
        pages = preview_navigation("employee")
        self.assertEqual(
            pages,
            ["Inicio", "Ventas", "Inventario", "Productos", "PRI AI"],
        )
        self.assertNotIn("Importaciones", pages)
        self.assertNotIn("Precios", pages)
        self.assertNotIn("Reportes", pages)

    def test_unknown_role_is_rejected(self):
        with self.assertRaises(ValueError):
            preview_permissions("super_admin")


if __name__ == "__main__":
    unittest.main()
