"""Tests for PRI Neural Engine's offline, synthetic experiment harness."""
import unittest

from src.pri_neural_engine.experiments import (
    build_synthetic_demand_series,
    run_synthetic_demand_experiment,
)


class PriNeuralEngineExperimentTests(unittest.TestCase):
    def test_synthetic_series_is_deterministic_and_explicitly_scoped(self):
        first = build_synthetic_demand_series()
        second = build_synthetic_demand_series()

        self.assertEqual(first, second)
        self.assertEqual(len(first), 56)
        self.assertEqual({row["branch_id"] for row in first}, {900001})
        self.assertEqual({row["product_id"] for row in first}, {900001})
        self.assertEqual(first[0]["sale_date"], "2026-01-01")

    def test_experiment_is_reproducible_and_marked_synthetic(self):
        first = run_synthetic_demand_experiment()
        second = run_synthetic_demand_experiment()

        self.assertEqual(first, second)
        self.assertEqual(first["experiment"]["data_classification"], "synthetic_only")
        self.assertFalse(first["experiment"]["uses_customer_data"])
        self.assertFalse(first["experiment"]["uses_network"])
        self.assertFalse(first["experiment"]["writes_database"])
        self.assertEqual(first["dataset"]["rows"], 56)
        self.assertEqual(len(first["forecast"]), 7)
        self.assertEqual(len(first["experiment_fingerprint"]), 64)

    def test_fourteen_day_horizon_is_supported(self):
        result = run_synthetic_demand_experiment(horizon_days=14)
        self.assertEqual(result["evaluation"]["horizon_days"], 14)
        self.assertEqual(len(result["forecast"]), 14)

    def test_rejects_invalid_dataset_length_and_dates(self):
        with self.assertRaises(ValueError):
            build_synthetic_demand_series(days=55)
        with self.assertRaises(ValueError):
            build_synthetic_demand_series(start_date="04-12-2026")

    def test_rejects_invalid_ids(self):
        with self.assertRaises(ValueError):
            build_synthetic_demand_series(branch_id=0)
        with self.assertRaises(ValueError):
            build_synthetic_demand_series(product_id=True)


if __name__ == "__main__":
    unittest.main()
