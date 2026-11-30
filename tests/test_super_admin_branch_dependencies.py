"""Regresión: las sucursales no se eliminan si conservan datos relacionados."""

import ast
from pathlib import Path
import unittest


class BranchDeletionDependenciesTests(unittest.TestCase):
    def test_branch_delete_guard_covers_all_tenant_relations(self):
        source_path = Path(__file__).resolve().parents[1] / "src" / "super_admin.py"
        tree = ast.parse(source_path.read_text(encoding="utf-8"))

        dependencies = None
        for node in tree.body:
            if isinstance(node, ast.Assign):
                if any(
                    isinstance(target, ast.Name)
                    and target.id == "DEPENDENCIAS_SUCURSAL"
                    for target in node.targets
                ):
                    dependencies = ast.literal_eval(node.value)
                    break

        self.assertIsNotNone(dependencies, "Falta DEPENDENCIAS_SUCURSAL")

        expected = {
            ("profiles", "supermarket_id"),
            ("user_supermarket_access", "supermarket_id"),
            ("products", "supermarket_id"),
            ("sales", "supermarket_id"),
            ("sale_items", "supermarket_id"),
            ("daily_sales", "supermarket_id"),
            ("inventory", "supermarket_id"),
            ("csv_imports", "supermarket_id"),
            ("price_history", "supermarket_id"),
            ("audit_logs", "supermarket_id"),
        }
        self.assertTrue(expected.issubset(set(dependencies)))


if __name__ == "__main__":
    unittest.main()
