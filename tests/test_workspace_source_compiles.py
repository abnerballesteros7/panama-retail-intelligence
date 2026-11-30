"""Compile the customer workspace entry points without starting Streamlit."""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class WorkspaceSourceCompileTests(unittest.TestCase):
    def test_dashboard_entrypoint_compiles(self):
        source = (ROOT / "dashboard.py").read_text(encoding="utf-8")
        compile(source, "dashboard.py", "exec")

    def test_workspace_module_compiles(self):
        source = (ROOT / "src" / "workspace.py").read_text(encoding="utf-8")
        compile(source, "src/workspace.py", "exec")


if __name__ == "__main__":
    unittest.main()
