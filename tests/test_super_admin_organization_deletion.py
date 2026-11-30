"""Regression tests for Super Admin organization deletion safeguards."""

import ast
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
ADMIN_SOURCE = (ROOT / "src" / "super_admin.py").read_text(encoding="utf-8")


class OrganizationDeletionGuardTests(unittest.TestCase):
    def test_only_branches_and_members_block_organization_deletion(self):
        tree = ast.parse(ADMIN_SOURCE)
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "mostrar_organizaciones"
        )
        function_source = ast.get_source_segment(ADMIN_SOURCE, function)
        constants = {
            node.value
            for node in ast.walk(function)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
        }

        self.assertIn("Supermarkets", constants)
        self.assertIn("organization_members", constants)
        self.assertNotIn("roles", constants)
        self.assertNotIn("tiene_roles", function_source)
        self.assertIn(
            "if tiene_sucursales or tiene_miembros:",
            function_source,
        )

    def test_role_cleanup_is_documented_as_database_cascade(self):
        self.assertIn(
            "roles.organization_id y role_permissions.role_id",
            ADMIN_SOURCE,
        )
        self.assertIn(
            "los elimina en cascada cuando la organización está vacía",
            ADMIN_SOURCE,
        )


if __name__ == "__main__":
    unittest.main()
