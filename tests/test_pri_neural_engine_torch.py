"""Optional PyTorch experiment tests; skipped when the ML extra is absent."""
import importlib.util
import unittest

from src.pri_neural_engine.torch_experiments import (
    run_synthetic_torch_demand_experiment,
)


@unittest.skipUnless(importlib.util.find_spec("torch"), "PyTorch extra not installed")
class PriNeuralEngineTorchTests(unittest.TestCase):
    def test_mlp_experiment_is_reproducible_and_synthetic(self):
        first = run_synthetic_torch_demand_experiment(
            days=84, horizon_days=7, epochs=30, seed=17
        )
        second = run_synthetic_torch_demand_experiment(
            days=84, horizon_days=7, epochs=30, seed=17
        )
        self.assertEqual(first, second)
        self.assertEqual(first["experiment"]["data_classification"], "synthetic_only")
        self.assertEqual(first["experiment"]["device"], "cpu")
        self.assertFalse(first["experiment"]["uses_customer_data"])
        self.assertFalse(first["experiment"]["uses_network"])
        self.assertFalse(first["experiment"]["writes_database"])
        self.assertEqual(len(first["forecast"]), 7)
        self.assertIn("mae", first["evaluation"]["neural_mlp"])
        self.assertIn("rmse", first["evaluation"]["seasonal_naive_7"])

    def test_invalid_training_parameters_are_rejected(self):
        with self.assertRaises(ValueError):
            run_synthetic_torch_demand_experiment(days=56)
        with self.assertRaises(ValueError):
            run_synthetic_torch_demand_experiment(epochs=10)
        with self.assertRaises(ValueError):
            run_synthetic_torch_demand_experiment(horizon_days=5)


if __name__ == "__main__":
    unittest.main()
