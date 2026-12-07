"""Tests for offline PRI Neural Engine training on caller-supplied daily series."""
import importlib.util
import unittest
from datetime import date, timedelta

from src.pri_neural_engine.demand_training import run_demand_model_experiment


def series(days=120):
    first = date(2026, 1, 1)
    rows = []
    weekly = (0.0, 0.8, 1.4, 0.4, 1.8, 2.6, 1.1)
    for index in range(days):
        rows.append({
            "branch_id": 12,
            "product_id": 99,
            "sale_date": (first + timedelta(days=index)).isoformat(),
            "units_sold": round(8 + index * 0.15 + weekly[index % 7], 3),
        })
    return rows


@unittest.skipUnless(importlib.util.find_spec("torch"), "PyTorch extra not installed")
class PriNeuralEngineDemandTrainingTests(unittest.TestCase):
    def test_training_is_reproducible_and_keeps_holdout_separate(self):
        rows = series()
        first = run_demand_model_experiment(rows, epochs=30, seed=17)
        second = run_demand_model_experiment(rows, epochs=30, seed=17)
        self.assertEqual(first, second)
        self.assertEqual(first["experiment"]["data_classification"], "caller_supplied_unverified")
        self.assertFalse(first["experiment"]["customer_data_authorization_verified"])
        self.assertFalse(first["experiment"]["database_writes"])
        self.assertFalse(first["experiment"]["network_calls"])
        self.assertEqual(first["dataset"]["rows"], 120)
        self.assertEqual(
            first["dataset"]["train_rows"] + first["dataset"]["validation_rows"] + first["dataset"]["holdout_rows"],
            first["dataset"]["rows"] - 7,
        )
        self.assertEqual(first["evaluation"]["method"], "chronological_70_15_15_train_validation_final_holdout")
        self.assertIn("mae", first["evaluation"]["validation"]["neural_mlp"])
        self.assertIn("mae", first["evaluation"]["final_holdout"]["seasonal_naive_7"])
        horizon_backtest = first["evaluation"]["final_holdout_horizon_backtest"]
        self.assertEqual(horizon_backtest["horizon_days"], 7)
        self.assertEqual(horizon_backtest["origins_count"], 2)
        self.assertEqual(horizon_backtest["scored_observations"], 14)
        self.assertEqual(len(horizon_backtest["by_lead_day"]), 7)
        self.assertEqual(len(first["forecast"]["units"]), 7)
        self.assertEqual(len(first["model_artifact"]["sha256"]), 64)
        self.assertTrue(first["model_artifact"]["content_base64"])

    def test_fourteen_day_forecast_is_supported(self):
        result = run_demand_model_experiment(series(), horizon_days=14, epochs=20)
        self.assertEqual(len(result["forecast"]["units"]), 14)
        self.assertEqual(
            result["evaluation"]["holdout_protocol"],
            "rolling_one_step_ahead_using_observed_prior_days",
        )
        self.assertTrue(result["evaluation"]["forecast_horizon_evaluated_on_holdout"])
        backtest = result["evaluation"]["final_holdout_horizon_backtest"]
        self.assertEqual(backtest["protocol"], "non_overlapping_rolling_origin_recursive_forecast")
        self.assertEqual(backtest["horizon_days"], 14)
        self.assertGreaterEqual(backtest["origins_count"], 1)
        self.assertGreaterEqual(backtest["scored_observations"], 14)
        self.assertEqual(len(backtest["by_lead_day"]), 14)

    def test_recursive_seasonal_baseline_repeats_weekly_pattern(self):
        rows = series(94)
        weekly = (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0)
        for index, row in enumerate(rows):
            row["units_sold"] = weekly[index % 7]
        result = run_demand_model_experiment(rows, horizon_days=14, epochs=20)
        baseline = result["evaluation"]["final_holdout_horizon_backtest"]["seasonal_naive_7"]
        self.assertEqual(baseline["mae"], 0.0)
        self.assertEqual(baseline["rmse"], 0.0)
        self.assertEqual(baseline["wape"], 0.0)

    def test_fourteen_day_horizon_requires_sufficient_validation_and_holdout(self):
        with self.assertRaisesRegex(ValueError, "al menos 94 observaciones"):
            run_demand_model_experiment(series(93), horizon_days=14, epochs=20)

    def test_restores_pytorch_process_global_settings_after_training(self):
        import torch

        original_threads = torch.get_num_threads()
        original_deterministic = torch.are_deterministic_algorithms_enabled()
        original_warn_only = (
            torch.is_deterministic_algorithms_warn_only_enabled()
            if hasattr(torch, "is_deterministic_algorithms_warn_only_enabled")
            else False
        )
        original_rng = torch.random.get_rng_state().clone()
        try:
            torch.set_num_threads(2)
            torch.use_deterministic_algorithms(False, warn_only=True)
            torch.random.default_generator.manual_seed(9876)
            expected_rng = torch.random.get_rng_state().clone()

            run_demand_model_experiment(series(), epochs=20, seed=17)

            self.assertEqual(torch.get_num_threads(), 2)
            self.assertFalse(torch.are_deterministic_algorithms_enabled())
            self.assertTrue(torch.is_deterministic_algorithms_warn_only_enabled())
            self.assertEqual(torch.random.get_rng_state().tolist(), expected_rng.tolist())
        finally:
            torch.use_deterministic_algorithms(
                original_deterministic, warn_only=original_warn_only
            )
            torch.set_num_threads(original_threads)
            torch.random.set_rng_state(original_rng)

    def test_rejects_short_history_missing_days_duplicates_and_mixed_scope(self):
        with self.assertRaises(ValueError):
            run_demand_model_experiment(series(83))
        missing = series()
        missing.pop(20)
        with self.assertRaises(ValueError):
            run_demand_model_experiment(missing)
        duplicate = series()
        duplicate[-1] = dict(duplicate[0])
        with self.assertRaises(ValueError):
            run_demand_model_experiment(duplicate)
        mixed = series()
        mixed[-1]["branch_id"] = 13
        with self.assertRaises(ValueError):
            run_demand_model_experiment(mixed)

    def test_rejects_non_finite_and_negative_units(self):
        invalid = series()
        invalid[10]["units_sold"] = float("nan")
        with self.assertRaises(ValueError):
            run_demand_model_experiment(invalid)
        invalid = series()
        invalid[10]["units_sold"] = -1
        with self.assertRaises(ValueError):
            run_demand_model_experiment(invalid)

    def test_rejects_invalid_horizon_and_training_parameters(self):
        with self.assertRaises(ValueError):
            run_demand_model_experiment(series(), horizon_days=5)
        with self.assertRaises(ValueError):
            run_demand_model_experiment(series(), epochs=10)
        with self.assertRaises(ValueError):
            run_demand_model_experiment(series(), seed=-1)


if __name__ == "__main__":
    unittest.main()
