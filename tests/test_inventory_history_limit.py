"""Tests for transparent inventory movement history limits."""
import unittest

from src.inventory import MOVEMENT_HISTORY_LIMIT, movement_history_notice


class InventoryHistoryLimitTests(unittest.TestCase):
    def test_notice_is_hidden_when_history_is_below_limit(self):
        self.assertIsNone(movement_history_notice(MOVEMENT_HISTORY_LIMIT - 1))

    def test_notice_is_hidden_when_total_equals_limit(self):
        self.assertIsNone(movement_history_notice(MOVEMENT_HISTORY_LIMIT))

    def test_notice_discloses_older_rows_when_extra_row_is_found(self):
        notice = movement_history_notice(MOVEMENT_HISTORY_LIMIT + 1)
        self.assertIn("100 movimientos más recientes", notice)
        self.assertIn("permanecen guardados", notice)

    def test_notice_remains_clear_above_limit(self):
        notice = movement_history_notice(MOVEMENT_HISTORY_LIMIT + 500)
        self.assertIn("100 movimientos más recientes", notice)


if __name__ == "__main__":
    unittest.main()
