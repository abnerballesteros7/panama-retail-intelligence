from __future__ import annotations
import tempfile
import unittest
from pathlib import Path
from tools.build_pri_clean_install import build_bundle, validate_dollar_quotes


class PriCleanInstallBuilderTests(unittest.TestCase):
    def make_repo(self, root: Path, omit_foodtrace: bool = False) -> None:
        (root / "bootstrap").mkdir(parents=True)
        (root / "migrations").mkdir()
        (root / "supabase" / "migrations").mkdir(parents=True)
        base = (
            "CREATE SCHEMA IF NOT EXISTS extensions;\n"
            "CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA extensions;\n"
            "CREATE SCHEMA IF NOT EXISTS vault;\n"
            "CREATE EXTENSION IF NOT EXISTS supabase_vault WITH SCHEMA vault;\n"
            "CREATE SCHEMA IF NOT EXISTS private;\n"
        )
        base += "".join(f"CREATE TABLE public.base_{i} (id bigint);\n" for i in range(19))
        (root / "bootstrap" / "pri_base_schema.sql").write_text(base, encoding="utf-8")
        (root / "bootstrap" / "pri_reference_catalog_seed.sql").write_text(
            "INSERT INTO public.permissions (permission_key) VALUES ('products.read');\n", encoding="utf-8")
        (root / "bootstrap" / "pri_ai_default_seed.sql").write_text(
            "INSERT INTO public.pri_ai_settings (id, model) VALUES (1, 'qwen');\n", encoding="utf-8")
        names = [
            "20261128043238_old_base_piece", "20261202001141_harden_defaults",
            "20261204224415_vault_hmac", "20261207213300_qwen_model",
            "20261211050000_module_entitlements",
        ]
        if not omit_foodtrace:
            names.append("20261211060000_foodtrace_core")
        for name in names:
            (root / "migrations" / f"{name}.sql").write_text(f"-- {name}\n", encoding="utf-8")
        (root / "supabase" / "migrations" / "20261211065000_newer_cli_migration.sql").write_text(
            "-- newer CLI migration\n", encoding="utf-8")

    def test_builds_ordered_bundle_and_skips_prebaseline_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, output = Path(tmp) / "repo", Path(tmp) / "generated"
            self.make_repo(root)
            files = build_bundle(root, output)
            names = [p.name for p in files]
            self.assertEqual(names[0], "20261130071644_pri_clean_base_schema.sql")
            self.assertEqual(names[1], "20261130071645_pri_reference_catalog_seed.sql")
            self.assertIn("20261211060000_foodtrace_core.sql", names)
            self.assertIn("20261211065000_newer_cli_migration.sql", names)
            self.assertEqual(names[-1], "20261211070000_pri_ai_default_seed.sql")
            self.assertNotIn("20261128043238_old_base_piece.sql", names)
            self.assertTrue((output / "manifest.json").is_file())
            config = (output / "supabase" / "config.toml").read_text(encoding="utf-8")
            self.assertIn('project_id = "pri-clean-install-validation"', config)
            self.assertIn("major_version = 17", config)
            self.assertIn("enabled = false", config)
            self.assertIn("db start", (output / "README.md").read_text(encoding="utf-8"))


    def test_ai_seed_is_ordered_after_all_migration_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, output = Path(tmp) / "repo", Path(tmp) / "generated"
            self.make_repo(root)
            late = root / "supabase" / "migrations" / "20261215000000_late_security_fix.sql"
            late.write_text("-- late security fix\\n", encoding="utf-8")
            files = build_bundle(root, output)
            names = [p.name for p in files]
            self.assertIn("20261215000000_late_security_fix.sql", names)
            self.assertEqual(names[-1], "20261215000001_pri_ai_default_seed.sql")

    def test_baseline_requires_crypto_and_vault_extensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            self.make_repo(root)
            base_path = root / "bootstrap" / "pri_base_schema.sql"
            base = base_path.read_text(encoding="utf-8")
            base_path.write_text(
                base.replace("CREATE EXTENSION IF NOT EXISTS supabase_vault WITH SCHEMA vault;\n", ""),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "Supabase Vault"):
                build_bundle(root, Path(tmp) / "generated")

    def test_baseline_rejects_broad_api_role_default_privileges(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            self.make_repo(root)
            base_path = root / "bootstrap" / "pri_base_schema.sql"
            base = base_path.read_text(encoding="utf-8")
            base_path.write_text(
                base + "ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public "
                "GRANT ALL ON TABLES TO anon;\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "broad default privileges"):
                build_bundle(root, Path(tmp) / "generated")

    def test_baseline_rejects_direct_sequence_and_trigger_function_grants(self):
        unsafe_grants = (
            ("GRANT ALL ON SEQUENCE public.example_id_seq TO anon;", "direct sequence privileges to anon"),
            ("GRANT USAGE ON SEQUENCE public.example_id_seq TO authenticated;", "direct sequence privileges to authenticated"),
            ("GRANT ALL ON FUNCTION public.sync_organization_member_role() TO anon;", "Trigger-only public functions"),
        )
        for grant, expected_error in unsafe_grants:
            with self.subTest(grant=grant), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "repo"
                self.make_repo(root)
                base_path = root / "bootstrap" / "pri_base_schema.sql"
                base = base_path.read_text(encoding="utf-8")
                base_path.write_text(base + grant + "\n", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, expected_error):
                    build_bundle(root, Path(tmp) / "generated")

    def test_refuses_to_overwrite_nonempty_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, output = Path(tmp) / "repo", Path(tmp) / "generated"
            self.make_repo(root)
            output.mkdir()
            (output / "keep.txt").write_text("keep", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                build_bundle(root, output)
            self.assertEqual((output / "keep.txt").read_text(encoding="utf-8"), "keep")

    def test_rejects_malformed_dollar_quote(self):
        with self.assertRaisesRegex(ValueError, "Malformed dollar-quote"):
            validate_dollar_quotes(
                "CREATE FUNCTION public.bad() RETURNS void AS $\nBEGIN NULL;\n$;",
                "broken.sql",
            )

    def test_requires_foodtrace_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            self.make_repo(root, omit_foodtrace=True)
            with self.assertRaisesRegex(ValueError, "Missing required migrations"):
                build_bundle(root, Path(tmp) / "generated")


if __name__ == "__main__":
    unittest.main()
