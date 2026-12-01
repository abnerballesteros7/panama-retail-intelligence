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


    def test_complete_calendar_assortment_contract_drives_forecast(self):
        from src.pri_intelligence.calendar import build_calendar_assortment_contract
        from src.pri_intelligence.pipeline import run_calendar_assortment_forecast

        days = calendar(45)
        contract = build_calendar_assortment_contract(
            start_date=days[0],
            end_date=days[-1],
            operating_dates=days,
            calendar_source="verified_branch_calendar_export",
            calendar_complete=True,
            assortment_coverage_start=days[0],
            assortment_coverage_end=days[-1],
            active_periods=[{"start_date": days[-42], "end_date": days[-1]}],
            assortment_source="verified_product_lifecycle_export",
            assortment_complete=True,
        )
        result = run_calendar_assortment_forecast(
            observations(days[-42:]),
            branch_id=12,
            product_id=99,
            calendar_assortment_contract=contract,
            horizon_days=7,
        )
        self.assertEqual(result["status"], "experimental_forecast")
        self.assertEqual(result["coverage"]["counts"]["not_assorted"], 3)
        self.assertEqual(len(result["forecast"]["forecast"]), 7)

    def test_unknown_assortment_history_blocks_forecast(self):
        from src.pri_intelligence.calendar import build_calendar_assortment_contract
        from src.pri_intelligence.pipeline import run_calendar_assortment_forecast

        days = calendar(45)
        contract = build_calendar_assortment_contract(
            start_date=days[0],
            end_date=days[-1],
            operating_dates=days,
            calendar_source="branch_calendar_export",
            calendar_complete=True,
            assortment_coverage_start=days[1],
            assortment_coverage_end=days[-1],
            active_periods=[{"start_date": days[1], "end_date": days[-1]}],
            assortment_source="partial_product_export",
            assortment_complete=False,
        )
        result = run_calendar_assortment_forecast(
            observations(days[1:]),
            branch_id=12,
            product_id=99,
            calendar_assortment_contract=contract,
        )
        self.assertEqual(result["status"], "not_forecastable")
        self.assertEqual(
            result["reason"], "incomplete_calendar_or_assortment_evidence"
        )
        self.assertIsNone(result["forecast"])

    def test_contract_date_mismatch_is_rejected(self):
        from src.pri_intelligence.pipeline import run_calendar_assortment_forecast

        contract = {
            "status": "complete",
            "forecast_eligible": True,
            "evidence_classification": "caller_supplied_not_verified",
            "calendar": {"operating_dates": ["2026-01-01"]},
            "assortment": {"daily": []},
        }
        with self.assertRaises(ValueError):
            run_calendar_assortment_forecast(
                [], branch_id=12, product_id=99,
                calendar_assortment_contract=contract,
            )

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