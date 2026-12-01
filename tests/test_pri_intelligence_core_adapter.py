"""Tests for the PRI Intelligence to PRI AI Core analytical adapter."""
import unittest
from datetime import date, timedelta

from src.pri_intelligence.adapter import build_forecast_analytical_result


def make_daily_series(days=42):
    start = date(2026, 1, 1)
    return [
        {
            "branch_id": 12,
            "product_id": 99,
            "sale_date": (start + timedelta(days=index)).isoformat(),
            "units_sold": float(5 + index // 7),
        }
        for index in range(days)
    ]


class ForecastAnalyticalAdapterTests(unittest.TestCase):
    def test_forecast_is_wrapped_in_core_contract(self):
        result = build_forecast_analytical_result(
            make_daily_series(),
            organization_id=4,
            horizon_days=7,
        )
        exported = result.to_dict()
        self.assertEqual(result.capability, "forecast_product_demand")
        self.assertEqual(result.status, "experimental")
        self.assertEqual(exported["scope"]["organization_id"], 4)
        self.assertEqual(exported["scope"]["branch_id"], 12)
        self.assertEqual(exported["scope"]["product_id"], 99)
        self.assertEqual(exported["period"]["observation_count"], 7)
        self.assertEqual(exported["unit"], "units")
        self.assertEqual(
            exported["provenance"]["classification"],
            "caller_supplied_not_verified",
        )
        self.assertIn("forecast", exported["payload"])
        self.assertTrue(exported["warnings"])

    def test_fourteen_day_horizon_is_preserved(self):
        result = build_forecast_analytical_result(
            make_daily_series(),
            organization_id="org-4",
            horizon_days=14,
        )
        exported = result.to_dict()
        self.assertEqual(exported["period"]["observation_count"], 14)
        self.assertEqual(exported["payload"]["horizon_days"], 14)

    def test_invalid_organization_scope_is_rejected(self):
        with self.assertRaises(ValueError):
            build_forecast_analytical_result(
                make_daily_series(),
                organization_id=" ",
            )

    def test_incomplete_series_is_rejected_by_forecasting_engine(self):
        with self.assertRaises(ValueError):
            build_forecast_analytical_result(
                make_daily_series(days=30),
                organization_id=4,
            )


if __name__ == "__main__":
    unittest.main()
