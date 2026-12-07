"""Tests for the Neural Engine to PRI AI Core analytical adapter."""
import unittest

from src.pri_neural_engine.analytical_adapter import (
    build_demand_training_analytical_result,
)


def experiment(data_classification="caller_supplied_unverified"):
    return {
        "experiment": {
            "model_version": "pri_demand_mlp_v1",
            "data_classification": data_classification,
        },
        "scope": {"branch_id": 12, "product_id": 34},
        "dataset": {
            "end_date": "2026-06-30",
            "fingerprint": {"value": "a" * 64},
        },
        "evaluation": {
            "selected_model_from_validation": "pri_demand_mlp_v1",
            "validation": {
                "neural_mlp": {"mae": 1.2},
                "seasonal_naive_7": {"mae": 2.0},
            },
            "final_holdout": {
                "neural_mlp": {"mae": 1.4, "rmse": 1.8, "wape": 0.12},
                "seasonal_naive_7": {"mae": 2.1, "rmse": 2.5, "wape": 0.18},
            },
            "forecast_horizon_evaluated_on_holdout": True,
            "final_holdout_horizon_backtest": {
                "horizon_days": 7,
                "protocol": "non_overlapping_rolling_origin_recursive_forecast",
                "origins_count": 1,
                "scored_observations": 7,
                "neural_mlp": {"mae": 1.6, "rmse": 2.0, "wape": 0.14},
                "seasonal_naive_7": {"mae": 2.2, "rmse": 2.6, "wape": 0.19},
            },
        },
        "forecast": {
            "horizon_days": 7,
            "units": [10, 11, 12, 13, 14, 15, 16],
        },
        "model_artifact": {
            "sha256": "b" * 64,
            "content_base64": "DO_NOT_COPY_INTO_CORE_RESULT",
        },
    }


class NeuralEngineAnalyticalAdapterTests(unittest.TestCase):
    def test_wraps_candidate_as_experimental_and_scoped(self):
        result = build_demand_training_analytical_result(
            experiment(), organization_id=7
        ).to_dict()
        self.assertEqual(result["status"], "experimental")
        self.assertEqual(result["scope"]["organization_id"], 7)
        self.assertEqual(result["scope"]["branch_id"], 12)
        self.assertEqual(result["scope"]["product_id"], 34)
        self.assertEqual(result["period"]["start_date"], "2026-07-01")
        self.assertEqual(result["period"]["end_date"], "2026-07-07")
        self.assertEqual(result["provenance"]["classification"], "caller_supplied_not_verified")
        self.assertEqual(result["model"]["evaluation_method"], "chronological_70_15_15_with_recursive_horizon_holdout")
        self.assertEqual(result["model"]["evaluation_metrics"]["horizon_holdout_mae"], 1.6)

    def test_synthetic_classification_is_preserved(self):
        result = build_demand_training_analytical_result(
            experiment("synthetic_demo"), organization_id=7
        ).to_dict()
        self.assertEqual(result["provenance"]["classification"], "synthetic")

    def test_artifact_bytes_are_never_exposed_to_core_payload(self):
        result = build_demand_training_analytical_result(
            experiment(), organization_id=7
        ).to_dict()
        self.assertNotIn("content_base64", result["payload"])
        self.assertEqual(result["payload"]["artifact_sha256"], "b" * 64)

    def test_invalid_organization_scope_is_rejected(self):
        for organization_id in (None, True, 0, "", "   "):
            with self.subTest(organization_id=organization_id):
                with self.assertRaises(ValueError):
                    build_demand_training_analytical_result(
                        experiment(), organization_id=organization_id
                    )

    def test_forecast_horizon_must_match_values(self):
        broken = experiment()
        broken["forecast"]["units"] = [1, 2]
        with self.assertRaises(ValueError):
            build_demand_training_analytical_result(broken, organization_id=7)

    def test_baseline_selection_uses_baseline_identity_and_no_mlp_artifact(self):
        sample = experiment()
        sample["evaluation"]["selected_model_from_validation"] = "seasonal_naive_7"
        result = build_demand_training_analytical_result(sample, organization_id=7).to_dict()
        self.assertEqual(result["model"]["name"], "seasonal_naive_7")
        self.assertEqual(result["model"]["version"], "seasonal_naive_7_v1")
        self.assertIsNone(result["payload"]["artifact_sha256"])
        self.assertEqual(result["payload"]["candidate_mlp_artifact_sha256"], "b" * 64)

    def test_rejects_non_finite_forecast_and_metrics(self):
        broken = experiment()
        broken["forecast"]["units"][0] = float("nan")
        with self.assertRaises(ValueError):
            build_demand_training_analytical_result(broken, organization_id=7)
        broken = experiment()
        broken["evaluation"]["final_holdout"]["neural_mlp"]["mae"] = float("inf")
        with self.assertRaises(ValueError):
            build_demand_training_analytical_result(broken, organization_id=7)

    def test_rejects_missing_multiday_holdout_evaluation(self):
        broken = experiment()
        broken["evaluation"]["forecast_horizon_evaluated_on_holdout"] = False
        with self.assertRaises(ValueError):
            build_demand_training_analytical_result(broken, organization_id=7)

    def test_rejects_malformed_sha256(self):
        broken = experiment()
        broken["model_artifact"]["sha256"] = "z" * 64
        with self.assertRaises(ValueError):
            build_demand_training_analytical_result(broken, organization_id=7)


if __name__ == "__main__":
    unittest.main()
