"""Tests for the coverage-gated PRI Intelligence forecast pipeline."""
import unittest
from datetime import date, timedelta

from src.pri_intelligence.pipeline import run_covered_product_forecast


def calendar(days=42):
    start = date(2026, 1, 1)
    return [(start + timedelta(days=i)).isoformat() for i in range(days)]


def observations(days):
    return [{"sale_date": day, "units_sold": float(index % 6)} for index, day in enumerate(days)]


class CoveredForecastPipelineTests(unittest.TestCase):
    def test_complete_coverage_runs_forecast(self):
        days = calendar(42)
        result = run_covered_product_forecast(
            observations(days), branch_id=12, product_id=99,
            calendar_dates=days, assortment_dates=days, horizon_days=14,
        )
        self.assertEqual(result["status"], "experimental_forecast")
        self.assertEqual(result["coverage"]["status"], "ready_for_baseline")
        self.assertEqual(len(result["forecast"]["forecast"]), 14)
        self.assertEqual(result["forecast"]["branch_id"], 12)
        self.assertEqual(result["forecast"]["product_id"], 99)

    def test_missing_observation_blocks_forecast(self):
        days = calendar(43)
        rows = observations(days[:-1])
        result = run_covered_product_forecast(
            rows, branch_id=12, product_id=99,
            calendar_dates=days, assortment_dates=days,
        )
        self.assertEqual(result["status"], "not_forecastable")
        self.assertEqual(result["reason"], "incomplete_coverage")
        self.assertIsNone(result["forecast"])

    def test_stockout_blocks_forecast_even_with_42_usable_days(self):
        days = calendar(43)
        result = run_covered_product_forecast(
            observations(days), branch_id=12, product_id=99,
            calendar_dates=days, assortment_dates=days,
            stockout_dates=[days[0]],
        )
        self.assertEqual(result["status"], "not_forecastable")
        self.assertEqual(result["reason"], "incomplete_coverage")

    def test_non_contiguous_assortment_blocks_forecast(self):
        days = calendar(43)
        assortment = [day for index, day in enumerate(days) if index != 20]
        rows = observations(assortment)
        result = run_covered_product_forecast(
            rows, branch_id=12, product_id=99,
            calendar_dates=days, assortment_dates=assortment,
        )
        self.assertEqual(result["coverage"]["status"], "ready_for_baseline")
        self.assertEqual(result["status"], "not_forecastable")
        self.assertEqual(result["reason"], "non_contiguous_assortment_or_calendar")

    def test_pre_assortment_days_do_not_break_contiguous_history(self):
        days = calendar(45)
        active = days[-42:]
        result = run_covered_product_forecast(
            observations(active), branch_id=12, product_id=99,
            calendar_dates=days, assortment_dates=active,
        )
        self.assertEqual(result["status"], "experimental_forecast")
        self.assertEqual(result["coverage"]["counts"]["not_assorted"], 3)

    def test_invalid_minimum_cannot_bypass_forecast_requirements(self):
        days = calendar(42)
        with self.assertRaises(ValueError):
            run_covered_product_forecast(
                observations(days), branch_id=12, product_id=99,
                calendar_dates=days, assortment_dates=days,
                minimum_observations=10,
            )


if __name__ == "__main__":
    unittest.main()