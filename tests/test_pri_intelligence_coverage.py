"""Tests for explicit PRI Intelligence daily coverage semantics."""
import unittest
from datetime import date, timedelta
from src.pri_intelligence.coverage import CoverageInputError, classify_daily_coverage

def dates(count=45):
    start = date(2026, 1, 1)
    return [(start + timedelta(days=i)).isoformat() for i in range(count)]

class DailyCoverageTests(unittest.TestCase):
    def test_explicit_zero_row_is_confirmed_zero(self):
        cal = dates(3)
        result = classify_daily_coverage([{"sale_date": cal[0], "units_sold": 4}, {"sale_date": cal[1], "units_sold": 0}], calendar_dates=cal, assortment_dates=cal, minimum_observations=1)
        self.assertEqual(result["daily"][1]["status"], "confirmed_zero")
        self.assertEqual(result["daily"][2]["status"], "missing_observation")

    def test_missing_row_is_never_filled_as_zero(self):
        cal = dates(3)
        result = classify_daily_coverage([{"sale_date": cal[0], "units_sold": 0}], calendar_dates=cal, assortment_dates=cal, minimum_observations=1)
        self.assertEqual(result["daily"][1]["status"], "missing_observation")
        self.assertIsNone(result["daily"][1]["units_sold"])
        self.assertEqual(result["status"], "incomplete_coverage")
        self.assertFalse(result["forecast_eligible"])

    def test_product_not_assorted_is_not_zero_demand(self):
        cal = dates(3)
        result = classify_daily_coverage([{"sale_date": cal[0], "units_sold": 2}], calendar_dates=cal, assortment_dates=cal[:1], minimum_observations=1)
        self.assertEqual(result["daily"][1]["status"], "not_assorted")
        self.assertTrue(result["forecast_eligible"])

    def test_stockout_censors_observation(self):
        cal = dates(3)
        rows = [{"sale_date": cal[0], "units_sold": 0}, {"sale_date": cal[1], "units_sold": 5}, {"sale_date": cal[2], "units_sold": 0}]
        result = classify_daily_coverage(rows, calendar_dates=cal, assortment_dates=cal, stockout_dates=[cal[0]], minimum_observations=1)
        self.assertEqual(result["daily"][0]["status"], "possible_stockout")
        self.assertEqual(result["daily"][0]["units_sold"], 0.0)
        self.assertEqual(result["daily"][1]["status"], "observed_sales")
        self.assertEqual(result["status"], "incomplete_coverage")

    def test_insufficient_history_is_distinct(self):
        cal = dates(5)
        result = classify_daily_coverage([{"sale_date": d, "units_sold": 1} for d in cal], calendar_dates=cal, assortment_dates=cal, minimum_observations=42)
        self.assertEqual(result["status"], "insufficient_history")
        self.assertEqual(result["usable_observations"], 5)

    def test_complete_series_with_confirmed_zeros_is_eligible(self):
        cal = dates(45)
        rows = [{"sale_date": d, "units_sold": 0 if i % 4 == 0 else 3} for i, d in enumerate(cal)]
        result = classify_daily_coverage(rows, calendar_dates=cal, assortment_dates=cal)
        self.assertEqual(result["status"], "ready_for_baseline")
        self.assertTrue(result["forecast_eligible"])
        self.assertEqual(result["usable_observations"], 45)

    def test_duplicate_dates_are_rejected(self):
        day = dates(1)[0]
        with self.assertRaises(CoverageInputError):
            classify_daily_coverage([{"sale_date": day, "units_sold": 1}, {"sale_date": day, "units_sold": 2}], calendar_dates=[day], assortment_dates=[day])

    def test_sales_outside_assortment_are_rejected(self):
        cal = dates(2)
        with self.assertRaises(CoverageInputError):
            classify_daily_coverage([{"sale_date": cal[1], "units_sold": 1}], calendar_dates=cal, assortment_dates=cal[:1])

    def test_stockout_dates_must_be_in_calendar(self):
        cal = dates(2)
        with self.assertRaises(CoverageInputError):
            classify_daily_coverage([], calendar_dates=cal, assortment_dates=cal, stockout_dates=[dates(3)[2]])

    def test_invalid_units_are_rejected(self):
        day = dates(1)[0]
        for value in (-1, float("nan"), float("inf"), True):
            with self.subTest(value=value):
                with self.assertRaises(CoverageInputError):
                    classify_daily_coverage([{"sale_date": day, "units_sold": value}], calendar_dates=[day], assortment_dates=[day])

if __name__ == "__main__":
    unittest.main()
