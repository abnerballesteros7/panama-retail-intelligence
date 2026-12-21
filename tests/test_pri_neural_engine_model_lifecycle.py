"""Tests for guarded PRI Neural Engine candidate lifecycle."""
import json
import tempfile
import unittest
from pathlib import Path

from src.pri_neural_engine.model_lifecycle import (
    append_candidate_record,
    build_candidate_record,
)
from tools.pri_neural_engine.run_synthetic_demand_demo import synthetic_daily_series


def fake_experiment():
    return {
        "experiment": {
            "model_version": "pri_demand_mlp_v1",
            "data_classification": "caller_supplied_unverified",
            "customer_data_authorization_verified": False,
        },
        "scope": {"branch_id": 1, "product_id": 2},
        "dataset": {
            "rows": 120,
            "start_date": "2026-01-01",
            "end_date": "2026-04-30",
            "fingerprint": {"value": "a" * 64},
        },
        "evaluation": {
            "validation": {
                "neural_mlp": {"mae": 2.0},
                "seasonal_naive_7": {"mae": 3.0},
            },
            "final_holdout": {"neural_mlp": {"mae": 2.4}},
        },
        "model_artifact": {"format": "pytorch_state_dict_base64", "sha256": "b" * 64},
    }


class PriNeuralEngineModelLifecycleTests(unittest.TestCase):
    def test_unverified_data_never_becomes_promotion_eligible(self):
        record = build_candidate_record(fake_experiment())
        self.assertEqual(record["decision"]["status"], "blocked")
        self.assertFalse(record["decision"]["promotion_eligible"])
        self.assertFalse(record["decision"]["activation_performed"])

    def test_synthetic_data_is_always_demo_only(self):
        record = build_candidate_record(
            fake_experiment(), data_classification="synthetic_demo"
        )
        self.assertFalse(record["decision"]["promotion_eligible"])
        self.assertTrue(any("simulados" in reason for reason in record["decision"]["reasons"]))

    def test_local_registry_rejects_self_declared_authorization(self):
        experiment = fake_experiment()
        experiment["experiment"]["customer_data_authorization_verified"] = True
        with self.assertRaisesRegex(ValueError, "flujo backend confiable"):
            build_candidate_record(
                experiment, data_classification="verified_authorized_real"
            )

    def test_baseline_failure_blocks_candidate(self):
        experiment = fake_experiment()
        experiment["evaluation"]["validation"]["neural_mlp"]["mae"] = 4.0
        record = build_candidate_record(experiment)
        self.assertFalse(record["decision"]["promotion_eligible"])

    def test_non_finite_metrics_are_rejected(self):
        experiment = fake_experiment()
        experiment["evaluation"]["validation"]["neural_mlp"]["mae"] = float("nan")
        with self.assertRaisesRegex(ValueError, "finitas"):
            build_candidate_record(experiment)

    def test_local_registry_is_append_only_and_idempotent_by_candidate_id(self):
        record = build_candidate_record(fake_experiment())
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "registry.jsonl"
            self.assertTrue(append_candidate_record(path, record))
            self.assertFalse(append_candidate_record(path, record))
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            self.assertEqual(json.loads(lines[0])["candidate_id"], record["candidate_id"])

    def test_demo_series_is_deterministic_and_bounded(self):
        first = synthetic_daily_series(100, 5)
        second = synthetic_daily_series(100, 5)
        self.assertEqual(first, second)
        with self.assertRaises(ValueError):
            synthetic_daily_series(83)


if __name__ == "__main__":
    unittest.main()
