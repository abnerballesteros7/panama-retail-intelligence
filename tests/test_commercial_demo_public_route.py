from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PublicCommercialDemoRouteTests(unittest.TestCase):
    def test_public_demo_route_is_checked_before_authentication(self):
        source = (ROOT / "dashboard.py").read_text(encoding="utf-8")
        route = source.index('if st.query_params.get("demo") == "1":')
        auth = source.index('if "profile" not in st.session_state')
        self.assertLess(route, auth)

    def test_authenticated_modules_are_imported_after_public_demo_gate(self):
        source = (ROOT / "dashboard.py").read_text(encoding="utf-8")
        route = source.index('if st.query_params.get("demo") == "1":')
        authenticated_import = source.index("from src.login_view import show_login")
        self.assertLess(route, authenticated_import)

    def test_public_demo_module_does_not_import_supabase(self):
        source = (ROOT / "src" / "commercial_demo.py").read_text(
            encoding="utf-8"
        ).lower()
        self.assertNotIn("from supabase", source)
        self.assertNotIn("import supabase", source)

    def test_demo_data_source_is_repository_local_csv(self):
        source = (ROOT / "src" / "commercial_demo.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('"processed"', source)
        self.assertIn('"historial_ventas.csv"', source)


if __name__ == "__main__":
    unittest.main()
