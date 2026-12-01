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

    def test_evaluation_fingerprint_is_stable_for_identical_runs(self):
        rows = daily_rows()
        first = forecast_product_demand(rows)
        second = forecast_product_demand(rows)

        self.assertEqual(first["evaluation_manifest"], second["evaluation_manifest"])
        self.assertEqual(first["evaluation_fingerprint"], second["evaluation_fingerprint"])
        self.assertEqual(first["evaluation_fingerprint"]["algorithm"], "sha256")
        self.assertEqual(
            first["evaluation_fingerprint"]["canonicalization"],
            "pri_forecast_evaluation_v1",
        )
        self.assertEqual(len(first["evaluation_fingerprint"]["value"]), 64)

    def test_evaluation_fingerprint_changes_with_horizon(self):
        rows = daily_rows()
        seven_days = forecast_product_demand(rows, horizon_days=7)
        fourteen_days = forecast_product_demand(rows, horizon_days=14)

        self.assertEqual(
            seven_days["dataset_fingerprint"], fourteen_days["dataset_fingerprint"]
        )
        self.assertNotEqual(
            seven_days["evaluation_fingerprint"]["value"],
            fourteen_days["evaluation_fingerprint"]["value"],
        )

    def test_manifest_records_engine_selection_and_temporal_contract(self):
        manifest = forecast_product_demand(daily_rows())["evaluation_manifest"]

        self.assertEqual(manifest["engine"]["id"], "pri_deterministic_baselines")
        self.assertEqual(manifest["engine"]["version"], "1")
        self.assertEqual(manifest["selection_metric"], "mae")
        self.assertEqual(manifest["selection_method"], "rolling_origin_with_final_holdout")
        self.assertEqual(manifest["model_order"], [
            "seasonal_naive_7", "moving_average_7", "naive_last", "linear_trend_28"
        ])
        self.assertEqual(manifest["temporal_validation"]["final_holdout_days"], 7)
        self.assertEqual(manifest["trend_window_days"], 28)

    def test_result_fingerprint_is_stable_for_identical_runs(self):
        rows = daily_rows()
        first = forecast_product_demand(rows)
        second = forecast_product_demand(rows)

        self.assertEqual(first["result_fingerprint"], second["result_fingerprint"])
        self.assertEqual(first["result_fingerprint"]["algorithm"], "sha256")
        self.assertEqual(
            first["result_fingerprint"]["canonicalization"],
            "pri_forecast_result_v1",
        )
        self.assertEqual(len(first["result_fingerprint"]["value"]), 64)

    def test_result_fingerprint_changes_when_dataset_changes(self):
        original = daily_rows()
        changed = [dict(row) for row in original]
        changed[25]["units_sold"] += 2

        first = forecast_product_demand(original)
        second = forecast_product_demand(changed)

        self.assertNotEqual(
            first["result_fingerprint"]["value"],
            second["result_fingerprint"]["value"],
        )

    def test_result_fingerprint_covers_metrics_and_forecast_output(self):
        result = forecast_product_demand(daily_rows())
        self.assertIn("selected_model", result)
        self.assertIn("backtest", result)
        self.assertIn("forecast", result)
        self.assertEqual(
            result["result_fingerprint"]["canonicalization"],
            "pri_forecast_result_v1",
        )

    def test_build_provenance_defaults_to_unknown_without_inventing_metadata(self):
        result = forecast_product_demand(daily_rows())
        provenance = result["build_provenance"]

        self.assertEqual(provenance["status"], "unknown")
        self.assertEqual(provenance["metadata_source"], "caller_supplied_unverified")
        self.assertFalse(provenance["claims_verified"])
        self.assertEqual(provenance["source_revision"], "unknown")
        self.assertEqual(provenance["dependency_lock_sha256"], "unknown")
        self.assertEqual(provenance["runtime_image_digest"], "unknown")

    def test_build_provenance_accepts_explicit_well_formed_claims(self):
        metadata = {
            "source_revision": "a" * 40,
            "dependency_lock_sha256": "b" * 64,
            "dependency_manifest_sha256": "c" * 64,
            "runtime_image_digest": "sha256:" + "d" * 64,
            "python_version": "3.13.2",
        }
        result = forecast_product_demand(daily_rows(), build_provenance=metadata)

        self.assertEqual(result["build_provenance"]["status"], "partially_declared")
        self.assertEqual(result["build_provenance"]["source_revision"], "a" * 40)
        self.assertFalse(result["build_provenance"]["claims_verified"])

    def test_build_provenance_changes_result_fingerprint(self):
        first = forecast_product_demand(daily_rows())
        second = forecast_product_demand(
            daily_rows(), build_provenance={"source_revision": "a" * 40}
        )

        self.assertNotEqual(
            first["result_fingerprint"]["value"],
            second["result_fingerprint"]["value"],
        )

    def test_build_provenance_rejects_malformed_or_unknown_fields(self):
        with self.assertRaises(ValueError):
            forecast_product_demand(
                daily_rows(), build_provenance={"source_revision": "main"}
            )
        with self.assertRaises(ValueError):
            forecast_product_demand(
                daily_rows(), build_provenance={"unreviewed_field": "value"}
            )

    def test_fingerprint_does_not_claim_source_authenticity(self):
        result = forecast_product_demand(daily_rows())

        self.assertEqual(result["data_classification"], "caller_supplied_not_verified")
        self.assertTrue(
            any("no autentica el POS/ERP" in warning for warning in result["limitations"])
        )


if __name__ == "__main__":
    unittest.main()
