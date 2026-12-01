"""Tests for fail-closed daily sales import completeness evidence."""
import unittest

from src.pri_intelligence.import_completeness import (
    evaluate_daily_sales_import_completeness,
)


class DailySalesImportCompletenessTests(unittest.TestCase):
    def _evaluate(self, **overrides):
        values = {
            "expected_observations": [
                {"product_id": 10, "sale_date": "2026-11-01"},
                {"product_id": 10, "sale_date": "2026-11-02"},
                {"product_id": 11, "sale_date": "2026-11-01"},
            ],
            "imported_observations": [
                {"product_id": 10, "sale_date": "2026-11-01", "quantity_sold": 0},
                {"product_id": 10, "sale_date": "2026-11-02", "quantity_sold": 3},
                {"product_id": 11, "sale_date": "2026-11-01", "quantity_sold": 1},
            ],
            "import_status": "completed",
            "rows_failed": 0,
            "expected_branch_id": 7,
            "imported_branch_id": 7,
        }
        values.update(overrides)
        return evaluate_daily_sales_import_completeness(**values)

    def test_exact_scope_is_complete_but_never_forecast_eligible(self):
        result = self._evaluate()
        self.assertEqual(result["status"], "complete")
        self.assertTrue(result["completeness_verified"])
        self.assertFalse(result["forecast_eligible"])

    def test_missing_row_is_not_zero_and_blocks_completeness(self):
        result = self._evaluate(imported_observations=[
            {"product_id": 10, "sale_date": "2026-11-01", "quantity_sold": 0},
            {"product_id": 11, "sale_date": "2026-11-01", "quantity_sold": 1},
        ])
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["missing_observations"], 1)
        self.assertIn("expected_observations_missing", result["reason_codes"])

    def test_unexpected_observation_blocks_completeness(self):
        result = self._evaluate(imported_observations=[
            {"product_id": 10, "sale_date": "2026-11-01"},
            {"product_id": 10, "sale_date": "2026-11-02"},
            {"product_id": 11, "sale_date": "2026-11-01"},
            {"product_id": 12, "sale_date": "2026-11-01"},
        ])
        self.assertEqual(result["unexpected_observations"], 1)
        self.assertFalse(result["completeness_verified"])

    def test_rejected_rows_block_completeness(self):
        result = self._evaluate(rows_failed=1)
        self.assertEqual(result["status"], "incomplete")
        self.assertIn("import_contains_rejected_rows", result["reason_codes"])

    def test_wrong_branch_fails_closed(self):
        result = self._evaluate(imported_branch_id=8)
        self.assertEqual(result["reason_codes"], ["branch_scope_mismatch"])

    def test_processing_or_failed_import_is_unavailable(self):
        result = self._evaluate(import_status="processing")
        self.assertEqual(result["reason_codes"], ["import_not_completed"])

    def test_duplicate_expected_or_imported_keys_are_rejected(self):
        result = self._evaluate(expected_observations=[
            {"product_id": 10, "sale_date": "2026-11-01"},
            {"product_id": 10, "sale_date": "2026-11-01"},
        ])
        self.assertEqual(result["reason_codes"], ["invalid_or_duplicate_observations"])

    def test_invalid_dates_are_rejected(self):
        result = self._evaluate(imported_observations=[
            {"product_id": 10, "sale_date": "2026-11-01"},
            {"product_id": 10, "sale_date": "2026-11-02"},
            {"product_id": 11, "sale_date": "not-a-date"},
        ])
        self.assertFalse(result["completeness_verified"])

    def test_zero_expected_scope_is_not_complete(self):
        result = self._evaluate(expected_observations=[], imported_observations=[])
        self.assertEqual(result["reason_codes"], ["expected_scope_empty_or_too_large"])

    def test_forecast_never_activates_even_when_scope_is_complete(self):
        result = self._evaluate()
        self.assertFalse(result["forecast_eligible"])


if __name__ == "__main__":
    unittest.main()
