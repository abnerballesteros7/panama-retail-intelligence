"""Static compilation checks for the PRI authentication entry points."""

import py_compile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class PriAuthSourceCompilationTests(unittest.TestCase):
    def test_authentication_modules_compile(self):
        modules = (
            "src/auth.py",
            "src/login_view.py",
            "src/super_admin.py",
            "dashboard.py",
        )
        for relative_path in modules:
            with self.subTest(module=relative_path):
                py_compile.compile(
                    str(ROOT / relative_path),
                    doraise=True,
                )


if __name__ == "__main__":
    unittest.main()
