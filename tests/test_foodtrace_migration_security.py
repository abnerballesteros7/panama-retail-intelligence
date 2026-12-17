from __future__ import annotations

import re
import unittest
from pathlib import Path


MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "20261211060000_foodtrace_core.sql"
)


class FoodTraceMigrationSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sql = MIGRATION.read_text(encoding="utf-8")

    def header(self, declaration: str) -> str:
        start = self.sql.index(declaration)
        end = self.sql.index("\nAS ", start)
        return self.sql[start:end]

    def test_privileged_implementations_live_in_private_schema(self):
        names = (
            "foodtrace_set_lot_quality_status",
            "foodtrace_post_receipt",
            "foodtrace_post_production",
            "foodtrace_post_dispatch",
        )
        for name in names:
            with self.subTest(function=name):
                header = self.header(
                    f"CREATE OR REPLACE FUNCTION private.{name}_impl("
                )
                self.assertIn("SECURITY DEFINER", header)
                self.assertIn(
                    f"CREATE OR REPLACE FUNCTION public.{name}(",
                    self.sql,
                )

    def test_public_rpc_adapters_are_security_invoker(self):
        names = (
            "foodtrace_set_lot_quality_status",
            "foodtrace_post_receipt",
            "foodtrace_post_production",
            "foodtrace_post_dispatch",
        )
        for name in names:
            with self.subTest(function=name):
                header = self.header(f"CREATE OR REPLACE FUNCTION public.{name}(")
                self.assertIn("SECURITY INVOKER", header)
                self.assertNotIn("SECURITY DEFINER", header)

    def test_private_implementations_require_authenticated_user_and_branch_access(self):
        for name in (
            "foodtrace_set_lot_quality_status",
            "foodtrace_post_receipt",
            "foodtrace_post_production",
            "foodtrace_post_dispatch",
        ):
            with self.subTest(function=name):
                start = self.sql.index(
                    f"CREATE OR REPLACE FUNCTION private.{name}_impl("
                )
                end = self.sql.find("\nCREATE OR REPLACE FUNCTION", start + 1)
                body = self.sql[start:] if end < 0 else self.sql[start:end]
                self.assertIn(
                    "IF auth.uid() IS NULL OR NOT private.foodtrace_can_access(",
                    body,
                )
        self.assertIn("auth.uid() IS NOT NULL", self.sql)

    def test_private_authorization_helper_is_not_exposed_and_rejects_anonymous_context(self):
        header = self.header("CREATE OR REPLACE FUNCTION private.foodtrace_can_access(")
        self.assertIn("SECURITY DEFINER", header)
        self.assertIn("auth.uid() IS NOT NULL", self.sql)
        normalized_sql = " ".join(self.sql.split())
        self.assertIn(
            "REVOKE ALL ON FUNCTION private.foodtrace_can_access(bigint,bigint,boolean) FROM PUBLIC, anon, authenticated;",
            normalized_sql,
        )
        self.assertIn(
            "GRANT EXECUTE ON FUNCTION private.foodtrace_can_access(bigint,bigint,boolean) TO authenticated;",
            normalized_sql,
        )

    def test_rpc_privileges_are_explicitly_restricted(self):
        for name in (
            "foodtrace_set_lot_quality_status",
            "foodtrace_post_receipt",
            "foodtrace_post_production",
            "foodtrace_post_dispatch",
        ):
            self.assertRegex(
                self.sql,
                rf"REVOKE ALL ON FUNCTION private\.{name}_impl\([^;]+\) "
                r"FROM PUBLIC, anon, authenticated;",
            )
            self.assertRegex(
                self.sql,
                rf"GRANT EXECUTE ON FUNCTION private\.{name}_impl\([^;]+\) "
                r"TO authenticated;",
            )
            self.assertRegex(
                self.sql,
                rf"REVOKE ALL ON FUNCTION public\.{name}\([^;]+\) "
                r"FROM PUBLIC, anon, authenticated;",
            )
            self.assertRegex(
                self.sql,
                rf"GRANT EXECUTE ON FUNCTION public\.{name}\([^;]+\) "
                r"TO authenticated;",
            )

    def test_shelf_life_rules_are_approved_scoped_and_non_overlapping(self):
        self.assertIn("CREATE TABLE IF NOT EXISTS public.foodtrace_shelf_life_rules", self.sql)
        self.assertIn("approval_reference text NOT NULL", self.sql)
        self.assertIn("approved_by uuid DEFAULT auth.uid()", self.sql)
        self.assertIn("'foodtrace_items','foodtrace_shelf_life_rules'", self.sql)
        self.assertIn("foodtrace_shelf_life_rules_id_seq", self.sql)
        self.assertIn("CREATE TRIGGER foodtrace_prevent_shelf_life_rule_overlap", self.sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS public.foodtrace_shelf_life_rule_events", self.sql)
        self.assertIn("CREATE TRIGGER foodtrace_audit_shelf_life_rule", self.sql)
        self.assertIn("GRANT SELECT ON public.foodtrace_shelf_life_rule_events TO authenticated", self.sql)
        self.assertIn("pg_catalog.pg_advisory_xact_lock", self.sql)
        header = self.header("CREATE OR REPLACE FUNCTION private.foodtrace_prevent_shelf_life_rule_overlap(")
        self.assertIn("SECURITY INVOKER", header)
        self.assertIn("shelf_life_days integer NOT NULL CHECK", self.sql)
        self.assertIn("NEW.approved_by := auth.uid()", self.sql)
        self.assertIn("NEW.created_by := auth.uid()", self.sql)
        self.assertIn("Una regla aprobada es inmutable", self.sql)
        self.assertIn("Cambiar la vigencia requiere un motivo nuevo", self.sql)
        self.assertIn("BEFORE INSERT OR UPDATE ON public.foodtrace_shelf_life_rules", self.sql)

    def test_shelf_life_audit_is_private_and_requires_owner_manager(self):
        header = self.header("CREATE OR REPLACE FUNCTION private.foodtrace_audit_shelf_life_rule(")
        self.assertIn("SECURITY DEFINER", header)
        self.assertIn("auth.uid() IS NULL OR NOT private.foodtrace_can_access(NEW.organization_id, NULL, true)", self.sql)
        self.assertIn(
            "REVOKE ALL ON FUNCTION private.foodtrace_audit_shelf_life_rule() FROM PUBLIC, anon, authenticated;",
            self.sql,
        )
        self.assertIn(
            "REVOKE INSERT, UPDATE, DELETE ON public.foodtrace_shelf_life_rule_events FROM authenticated;",
            self.sql,
        )

    def test_foodtrace_public_schema_has_no_security_definer_rpc(self):
        declarations = re.findall(
            r"CREATE OR REPLACE FUNCTION public\.foodtrace_[^(]+\([\s\S]*?\nAS ",
            self.sql,
        )
        self.assertEqual(len(declarations), 4)
        for declaration in declarations:
            self.assertIn("SECURITY INVOKER", declaration)
            self.assertNotIn("SECURITY DEFINER", declaration)


if __name__ == "__main__":
    unittest.main()
