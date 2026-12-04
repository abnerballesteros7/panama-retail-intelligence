"""Unit tests for conservative sales anomaly detection."""

import unittest

from src.pri_intelligence.anomaly_detection import (
    SalesAnomalyInputError,
    detect_sales_anomalies,
)


class SalesAnomalyDetectionTests(unittest.TestCase):
    def test_detects_drop_against_preceding_observed_days(self):
        observations = [
            {"date": f"2026-11-{day:02d}", "units_sold": 20}
            for day in range(1, 9)
        ]
        observations.append({"date": "2026-11-10", "units_sold": 5})

        result = detect_sales_anomalies(observations)

        self.assertEqual(len(result["anomalies"]), 1)
        self.assertEqual(result["anomalies"][0]["type"], "drop")
        self.assertEqual(result["anomalies"][0]["relative_change_percent"], -75.0)
        self.assertEqual(result["anomalies"][0]["baseline_observations"], 8)

    def test_detects_spike_without_dividing_by_zero(self):
        observations = [
            {"date": f"2026-11-{day:02d}", "units_sold": 0}
            for day in range(1, 9)
        ]
        observations.append({"date": "2026-11-09", "units_sold": 12})

        result = detect_sales_anomalies(observations)

        self.assertEqual(result["anomalies"][0]["type"], "spike")
        self.assertIsNone(result["anomalies"][0]["relative_change_percent"])

    def test_missing_calendar_dates_are_not_filled_with_zero(self):
        observations = [
            {"date": f"2026-11-{day:02d}", "units_sold": 10}
            for day in range(1, 8)
        ]
        observations.append({"date": "2026-11-20", "units_sold": 2})

        result = detect_sales_anomalies(observations)

        self.assertEqual(result["observed_days"], 8)
        self.assertEqual(result["anomalies"][0]["date"], "2026-11-20")
        self.assertEqual(result["anomalies"][0]["baseline_observations"], 7)

    def test_insufficient_history_does_not_generate_alert(self):
        result = detect_sales_anomalies([
            {"date": "2026-11-01", "units_sold": 100},
            {"date": "2026-11-02", "units_sold": 1},
        ])

        self.assertEqual(result["anomalies"], [])
        self.assertEqual(result["days_without_sufficient_history"], 2)

    def test_duplicate_dates_are_rejected(self):
        with self.assertRaises(SalesAnomalyInputError):
            detect_sales_anomalies([
                {"date": "2026-11-01", "units_sold": 1},
                {"date": "2026-11-01", "units_sold": 2},
            ])

    def test_non_finite_units_are_rejected(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaises(SalesAnomalyInputError):
                    detect_sales_anomalies([
                        {"date": "2026-11-01", "units_sold": value},
                    ])

    def test_negative_units_are_rejected(self):
        with self.assertRaises(SalesAnomalyInputError):
            detect_sales_anomalies([
                {"date": "2026-11-01", "units_sold": -1},
            ])


if __name__ == "__main__":
    unittest.main()
