"""Tests for the provider-neutral PRI Intelligence analysis bundle."""
import unittest
from datetime import date, timedelta

from src.pri_intelligence.analysis_bundle import build_product_intelligence_bundle


def rows(days=70):
    start = date(2026, 1, 1)
    return [
        {
            "branch_id": 12,
            "product_id": 34,
            "sale_date": (start + timedelta(days=i)).isoformat(),
            "units_sold": float(10 + (i % 7)),
        }
        for i in range(days)
    ]


class ProductIntelligenceBundleTests(unittest.TestCase):
    def test_combines_anomaly_and_forecast_under_same_scope(self):
        result = build_product_intelligence_bundle(rows(), organization_id=7)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["scope"], {
            "organization_id": 7, "branch_id": 12, "product_id": 34
        })
        self.assertEqual(result["anomaly_analysis"]["status"], "success")
        self.assertEqual(result["demand_forecast"]["status"], "experimental")
        self.assertEqual(result["provenance"]["classification"], "caller_supplied_not_verified")

    def test_short_history_keeps_anomalies_but_blocks_forecast(self):
        result = build_product_intelligence_bundle(rows(10), organization_id=7)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["anomaly_analysis"]["status"], "success")
        self.assertEqual(result["demand_forecast"]["status"], "insufficient_data")
        self.assertEqual(result["demand_forecast"]["forecast"], [])

    def test_mixed_branch_or_product_is_rejected(self):
        mixed = rows(10)
        mixed[-1]["branch_id"] = 13
        with self.assertRaises(ValueError):
            build_product_intelligence_bundle(mixed, organization_id=7)

    def test_duplicate_dates_are_rejected(self):
        duplicate = rows(10)
        duplicate[-1]["sale_date"] = duplicate[0]["sale_date"]
        with self.assertRaises(ValueError):
            build_product_intelligence_bundle(duplicate, organization_id=7)

    def test_untrusted_or_missing_organization_scope_is_rejected(self):
        for value in (None, True, 0, " "):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    build_product_intelligence_bundle(rows(10), organization_id=value)

    def test_missing_dates_are_not_filled_with_zero(self):
        incomplete = rows(10)
        incomplete.pop(4)
        result = build_product_intelligence_bundle(incomplete, organization_id=7)
        self.assertEqual(
            result["period"]["observations"], 9
        )
        self.assertEqual(
            result["anomaly_analysis"]["period"]["observation_count"], 9
        )


if __name__ == "__main__":
    unittest.main()
