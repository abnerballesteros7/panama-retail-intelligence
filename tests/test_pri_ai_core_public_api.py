"""Public API tests for the PRI AI Core cognitive entry point."""
import unittest

from src.pri_ai_core import orchestrate_turn, run_cognitive_turn


class PriAICorePublicApiTests(unittest.TestCase):
    def test_canonical_cognitive_entry_point_is_exported(self):
        self.assertTrue(callable(run_cognitive_turn))

    def test_legacy_orchestrator_name_remains_backward_compatible(self):
        self.assertIs(orchestrate_turn, run_cognitive_turn)


if __name__ == "__main__":
    unittest.main()
