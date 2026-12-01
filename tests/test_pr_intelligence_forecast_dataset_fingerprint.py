"""Reproducible fingerprints for normalized forecast input datasets."""
import unittest
from datetime import date, timedelta

from src.pri_intelligence.forecasting import forecast_product_demand


def daily_rows(days=56, *, branch_id=11, product_id=101):
    start = date(2026, 1, 1)
    return [
        {
            "branch_id": branch_id,
            "product_id": product_id,
            "sale_date": (start + timedelta(days=index)).isoformat(),
            "units_sold": float(3 + index % 7),
        }
        for index in range(days)
    ]


class ForecastDatasetFingerprintTests(unittest.TestCase):
    def test_fingerprint_is_stable_when_input_rows_are_reordered(self):
        rows = daily_rows()
        original = forecast_product_demand(rows)["dataset_fingerprint"]
        reordered = forecast_product_demand(list(reversed(rows)))["dataset_fingerprint"]

        self.assertEqual(original, reordered)
        self.assertEqual(original["algorithm"], "sha256")
        self.assertEqual(original["canonicalization"], "pri_forecast_daily_series_v1")
        self.assertEqual(len(original["value"]), 64)

    def test_fingerprint_changes_when_a_daily_value_changes(self):
        original = daily_rows()
        changed = [dict(row) for row in original]
        changed[20]["units_sold"] += 1

        original_hash = forecast_product_demand(original)["dataset_fingerprint"]["value"]
        changed_hash = forecast_product_demand(changed)["dataset_fingerprint"]["value"]

        self.assertNotEqual(original_hash, changed_hash)

    def test_fingerprint_is_scoped_to_branch_and_product(self):
        rows = daily_rows()
        baseline = forecast_product_demand(rows)["dataset_fingerprint"]["value"]
        other_branch = forecast_product_demand(
            daily_rows(branch_id=12)
        )["dataset_fingerprint"]["value"]
        other_product = forecast_product_demand(
            daily_rows(product_id=102)
        )["dataset_fingerprint"]["value"]

        self.assertNotEqual(baseline, other_branch)
        self.assertNotEqual(baseline, other_product)

    def test_fingerprint_does_not_claim_source_authenticity(self):
        result = forecast_product_demand(daily_rows())

        self.assertEqual(result["data_classification"], "caller_supplied_not_verified")
        self.assertTrue(
            any("no autentica el POS/ERP" in warning for warning in result["limitations"])
        )


if __name__ == "__main__":
    unittest.main()
