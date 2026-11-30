"""Regression tests for Super Admin organization deletion safeguards."""

import ast
from pathlib import Path
import unittest


class OrganizationDeletionGuardTests(unittest.TestCase):
    def test_only_branches_and_members_block_organization_deletion(self):
        source_path = (
            Path(__file__).resolve().parents[1]
            / "src"
            / "super_admin.py"
        )
        tree = ast.parse(source_path.read_text(encoding="utf-8"))

        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "mostrar_organizaciones"
        )
        source = ast.unparse(function)

        self.assertIn('"Supermarkets"', source)
        self.assertIn('"organization_members"', source)
        self.assertNotIn('"roles"', source)
        self.assertNotIn("tiene_roles", source)

    def test_role_cleanup_is_documented_as_database_cascade(self):
        source_path = (
            Path(__file__).resolve().parents[1]
            / "src"
            / "super_admin.py"
        )
        source = source_path.read_text(encoding="utf-8")
        self.assertIn(
            "roles.organization_id y role_permissions.role_id",
            source,
        )
        self.assertIn(
            "se elimina en cascada cuando la organización está vacía",
            source,
        )


if __name__ == "__main__":
    unittest.main()
