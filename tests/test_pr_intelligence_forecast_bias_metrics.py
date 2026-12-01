"""Focused tests for signed forecast-error metrics."""
import unittest

from src.pri_intelligence.forecasting import _error_metrics


class ForecastBiasMetricTests(unittest.TestCase):
    def test_overforecast_has_positive_bias(self):
        metrics = _error_metrics([10, 10, 10], [12, 12, 12])
        self.assertEqual(metrics["mae"], 2.0)
        self.assertEqual(metrics["wape"], 0.2)
        self.assertEqual(metrics["bias_units_per_day"], 2.0)
        self.assertEqual(metrics["bias_pct"], 0.2)
        self.assertEqual(metrics["observations"], 3)

    def test_underforecast_has_negative_bias(self):
        metrics = _error_metrics([10, 10, 10], [8, 8, 8])
        self.assertEqual(metrics["bias_units_per_day"], -2.0)
        self.assertEqual(metrics["bias_pct"], -0.2)

    def test_offsetting_errors_can_have_zero_bias_but_nonzero_mae(self):
        metrics = _error_metrics([10, 10], [12, 8])
        self.assertEqual(metrics["mae"], 2.0)
        self.assertEqual(metrics["bias_units_per_day"], 0.0)
        self.assertEqual(metrics["bias_pct"], 0.0)

    def test_percentage_metrics_are_undefined_for_zero_actual_demand(self):
        metrics = _error_metrics([0, 0], [2, 4])
        self.assertEqual(metrics["mae"], 3.0)
        self.assertEqual(metrics["bias_units_per_day"], 3.0)
        self.assertIsNone(metrics["wape"])
        self.assertIsNone(metrics["bias_pct"])

    def test_rejects_empty_or_unequal_metric_windows(self):
        with self.assertRaises(ValueError):
            _error_metrics([], [])
        with self.assertRaises(ValueError):
            _error_metrics([1, 2], [1])


if __name__ == "__main__":
    unittest.main()
