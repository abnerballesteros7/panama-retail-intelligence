"""Offline tests for the experimental PRI demand-forecasting baselines."""
import unittest
from datetime import date, datetime, timedelta

from src.pri_intelligence.forecasting import (
    ForecastInputError,
    forecast_product_demand,
)


def weekly_fixture(days=56, *, branch_id=11, product_id=101):
    start = date(2026, 1, 1)
    weekly_pattern = [2, 3, 4, 5, 6, 8, 7]
    rows = []
    for offset in range(days):
        rows.append({
            "branch_id": branch_id,
            "product_id": product_id,
            "sale_date": (start + timedelta(days=offset)).isoformat(),
            "units_sold": weekly_pattern[offset % 7],
        })
    return rows


class PriDemandForecastTests(unittest.TestCase):
    def test_selects_weekly_seasonal_baseline_for_weekly_pattern(self):
        result = forecast_product_demand(weekly_fixture(), horizon_days=7)
        self.assertEqual(result["status"], "experimental_baseline")
        self.assertEqual(result["selected_model"], "seasonal_naive_7")
        self.assertEqual(len(result["forecast"]), 7)
        self.assertEqual(
            [item["predicted_units"] for item in result["forecast"]],
            [2, 3, 4, 5, 6, 8, 7],
        )
        self.assertEqual(result["backtest"]["selection_period"]["models"]["seasonal_naive_7"]["mae"], 0.0)

    def test_supports_fourteen_day_horizon_and_extends_weekly_pattern(self):
        result = forecast_product_demand(weekly_fixture(), horizon_days=14)
        values = [item["predicted_units"] for item in result["forecast"]]
        self.assertEqual(len(values), 14)
        self.assertEqual(values[:7], values[7:])

    def test_sorts_rows_before_validating_and_forecasting(self):
        rows = weekly_fixture()
        result = forecast_product_demand(list(reversed(rows)))
        self.assertEqual(result["history"]["days"], 56)
        self.assertEqual(result["history"]["start_date"], "2026-01-01")

    def test_rejects_missing_calendar_days_instead_of_assuming_zero(self):
        rows = weekly_fixture()
        del rows[10]
        with self.assertRaisesRegex(ForecastInputError, "días faltantes"):
            forecast_product_demand(rows)

    def test_rejects_datetime_values_for_daily_sale_date(self):
        rows = weekly_fixture()
        rows[0]["sale_date"] = datetime(2026, 1, 1, 12, 30)
        with self.assertRaisesRegex(ForecastInputError, "fecha diaria sin hora"):
            forecast_product_demand(rows)

    def test_rejects_duplicate_dates(self):
        rows = weekly_fixture()
        rows.append(dict(rows[0]))
        with self.assertRaisesRegex(ForecastInputError, "duplicadas"):
            forecast_product_demand(rows)

    def test_rejects_mixed_branches_or_products(self):
        rows = weekly_fixture()
        rows[-1]["branch_id"] = 12
        with self.assertRaisesRegex(ForecastInputError, "una sola sucursal"):
            forecast_product_demand(rows)

    def test_rejects_negative_or_non_finite_units(self):
        for invalid in (-1, float("nan"), float("inf")):
            rows = weekly_fixture()
            rows[0]["units_sold"] = invalid
            with self.subTest(invalid=invalid):
                with self.assertRaises(ForecastInputError):
                    forecast_product_demand(rows)

    def test_rejects_non_positive_identifiers(self):
        rows = weekly_fixture()
        rows[0]["product_id"] = 0
        with self.assertRaisesRegex(ForecastInputError, "product_id"):
            forecast_product_demand(rows)

    def test_rejects_short_history(self):
        with self.assertRaisesRegex(ForecastInputError, "al menos 42 días"):
            forecast_product_demand(weekly_fixture(days=20))

    def test_final_holdout_is_separate_from_model_selection(self):
        result = forecast_product_demand(weekly_fixture(days=56))
        holdout = result["backtest"]["final_holdout"]
        selection = result["backtest"]["selection_period"]

        self.assertLess(holdout["training_end_date"], holdout["evaluation_start_date"])
        self.assertEqual(holdout["evaluation_start_date"], "2026-02-19")
        self.assertEqual(holdout["evaluation_end_date"], "2026-02-25")
        self.assertEqual(holdout["selected_model"], result["selected_model"])
        self.assertEqual(
            holdout["models"][result["selected_model"]]["observations"],
            7,
        )
        self.assertGreater(
            selection["models"][result["selected_model"]]["backtest_folds"],
            0,
        )

    def test_rejects_history_too_short_for_independent_holdout(self):
        with self.assertRaisesRegex(ForecastInputError, "al menos 42 días"):
            forecast_product_demand(weekly_fixture(days=41))

    def test_rejects_unsupported_horizon(self):
        with self.assertRaisesRegex(ForecastInputError, "7 o 14"):
            forecast_product_demand(weekly_fixture(), horizon_days=30)

    def test_final_holdout_values_do_not_change_model_selection(self):
        original = weekly_fixture(days=56)
        altered = [dict(row) for row in original]
        for index, row in enumerate(altered[-7:]):
            row["units_sold"] = 1000 + index

        baseline_result = forecast_product_demand(original)
        altered_result = forecast_product_demand(altered)

        self.assertEqual(
            baseline_result["selected_model"],
            altered_result["selected_model"],
        )
        self.assertEqual(
            baseline_result["backtest"]["selection_period"]["models"],
            altered_result["backtest"]["selection_period"]["models"],
        )
        self.assertNotEqual(
            baseline_result["backtest"]["final_holdout"]["models"],
            altered_result["backtest"]["final_holdout"]["models"],
        )

    def test_selection_backtest_has_at_least_three_complete_folds(self):
        result = forecast_product_demand(weekly_fixture(days=42))
        for metrics in result["backtest"]["selection_period"]["models"].values():
            self.assertGreaterEqual(metrics["backtest_folds"], 3)
            self.assertEqual(
                metrics["observations"],
                metrics["backtest_folds"] * 7,
            )

    def test_zero_error_tie_uses_documented_deterministic_model_order(self):
        rows = weekly_fixture(days=56)
        for row in rows:
            row["units_sold"] = 0

        result = forecast_product_demand(rows)
        self.assertEqual(result["selected_model"], "seasonal_naive_7")

    def test_wape_is_null_when_backtest_actuals_sum_to_zero(self):
        rows = weekly_fixture()
        for row in rows:
            row["units_sold"] = 0
        result = forecast_product_demand(rows)
        for metrics in result["backtest"]["selection_period"]["models"].values():
            self.assertIsNone(metrics["wape"])


if __name__ == "__main__":
    unittest.main()
