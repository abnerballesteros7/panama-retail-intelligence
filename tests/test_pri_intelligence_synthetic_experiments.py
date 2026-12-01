"""Synthetic demand-pattern experiments for PRI Intelligence.

These tests exercise the current deterministic baselines without customer data,
network access, provider calls, or database access.
"""
import unittest
from datetime import date, timedelta

from src.pri_intelligence.forecasting import forecast_product_demand


def synthetic_series(values, *, branch_id=11, product_id=101):
    start = date(2026, 1, 1)
    return [
        {
            "branch_id": branch_id,
            "product_id": product_id,
            "sale_date": (start + timedelta(days=index)).isoformat(),
            "units_sold": value,
        }
        for index, value in enumerate(values)
    ]


class PriSyntheticDemandExperiments(unittest.TestCase):
    def test_linear_trend_baseline_handles_gradual_growth(self):
        values = [5 + index * 0.5 for index in range(56)]
        result = forecast_product_demand(synthetic_series(values))
        metrics = result["backtest"]["selection_period"]["models"]

        self.assertLess(
            metrics["linear_trend_28"]["mae"],
            metrics["naive_last"]["mae"],
        )
        self.assertLess(
            metrics["linear_trend_28"]["mae"],
            metrics["seasonal_naive_7"]["mae"],
        )
        self.assertEqual(result["selected_model"], "linear_trend_28")
        self.assertEqual(result["history"]["days"], 56)
        self.assertEqual(len(result["forecast"]), 7)

    def test_intermittent_demand_is_measured_without_filling_missing_dates(self):
        values = [10 if index % 11 == 0 else 0 for index in range(56)]
        result = forecast_product_demand(synthetic_series(values))
        metrics = result["backtest"]["selection_period"]["models"]

        self.assertLess(metrics["naive_last"]["mae"], metrics["moving_average_7"]["mae"])
        self.assertTrue(all(item["predicted_units"] >= 0 for item in result["forecast"]))

    def test_confirmed_zero_demand_has_zero_mae_and_undefined_wape(self):
        result = forecast_product_demand(synthetic_series([0] * 56))

        for metrics in result["backtest"]["selection_period"]["models"].values():
            self.assertEqual(metrics["mae"], 0.0)
            self.assertIsNone(metrics["wape"])

    def test_level_shift_uses_recent_level_for_forward_forecast(self):
        values = [3] * 35 + [10] * 21
        result = forecast_product_demand(synthetic_series(values))

        self.assertEqual(
            [item["predicted_units"] for item in result["forecast"]],
            [10.0] * 7,
        )
        self.assertEqual(result["backtest"]["method"], "rolling_origin_with_final_holdout")
        self.assertGreater(result["backtest"]["selection_period"]["models"]["naive_last"]["backtest_folds"], 0)

    def test_weekly_seasonality_with_trend_remains_evaluable(self):
        weekly_pattern = [2, 3, 4, 5, 6, 8, 7]
        values = [
            weekly_pattern[index % 7] + index * 0.2
            for index in range(56)
        ]
        result = forecast_product_demand(synthetic_series(values))

        self.assertEqual(result["backtest"]["method"], "rolling_origin_with_final_holdout")
        self.assertEqual(
            set(result["backtest"]["selection_period"]["models"]),
            {
                "seasonal_naive_7",
                "moving_average_7",
                "naive_last",
                "linear_trend_28",
            },
        )
        self.assertTrue(
            all(
                metrics["observations"] > 0
                for metrics in result["backtest"]["selection_period"]["models"].values()
            )
        )

    def test_declining_trend_never_returns_negative_unit_forecasts(self):
        values = [max(0, 12 - index * 0.6) for index in range(56)]
        result = forecast_product_demand(synthetic_series(values), horizon_days=14)

        self.assertEqual(len(result["forecast"]), 14)
        self.assertTrue(
            all(item["predicted_units"] >= 0 for item in result["forecast"])
        )


if __name__ == "__main__":
    unittest.main()
