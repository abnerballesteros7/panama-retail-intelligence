"""Tests for transparent import history limits."""
import unittest

from src.imports import IMPORT_HISTORY_LIMIT, import_history_notice


class ImportHistoryLimitTests(unittest.TestCase):
    def test_notice_is_hidden_below_history_limit(self):
        self.assertIsNone(import_history_notice(IMPORT_HISTORY_LIMIT - 1))

    def test_notice_is_hidden_when_total_equals_history_limit(self):
        self.assertIsNone(import_history_notice(IMPORT_HISTORY_LIMIT))

    def test_notice_discloses_older_imports_when_extra_row_is_found(self):
        notice = import_history_notice(IMPORT_HISTORY_LIMIT + 1)
        self.assertIn("100 importaciones más recientes", notice)
        self.assertIn("permanecen guardados", notice)

    def test_notice_is_stable_above_history_limit(self):
        notice = import_history_notice(IMPORT_HISTORY_LIMIT + 20)
        self.assertIn("100 importaciones más recientes", notice)


if __name__ == "__main__":
    unittest.main()
