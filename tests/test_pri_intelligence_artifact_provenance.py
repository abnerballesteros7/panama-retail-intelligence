"""Tests for the forecast evaluation artifact provenance envelope."""
import unittest
from datetime import date, timedelta

from src.pri_intelligence.artifact_provenance import (
    EvaluationArtifactError,
    build_evaluation_artifact,
)
from src.pri_intelligence.forecasting import forecast_product_demand


def daily_rows(days=56):
    start = date(2026, 1, 1)
    return [
        {
            "branch_id": 11,
            "product_id": 101,
            "sale_date": (start + timedelta(days=index)).isoformat(),
            "units_sold": float(3 + index % 7),
        }
        for index in range(days)
    ]


class EvaluationArtifactProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.result = forecast_product_demand(daily_rows())
        self.complete = {
            "source_revision": "a" * 40,
            "dependency_lock_sha256": "b" * 64,
            "runtime_python": "3.13.0",
            "container_image_digest": "sha256:" + "c" * 64,
        }

    def test_unknown_values_remain_explicit_and_status_is_partial(self):
        artifact = build_evaluation_artifact(self.result)

        self.assertEqual(artifact["provenance_status"], "partial")
        self.assertEqual(
            artifact["missing_provenance_fields"],
            [
                "source_revision",
                "dependency_lock_sha256",
                "runtime_python",
                "container_image_digest",
            ],
        )
        self.assertTrue(
            all(value == "unknown" for value in artifact["execution_provenance"].values())
        )

    def test_complete_explicit_provenance_is_identified(self):
        artifact = build_evaluation_artifact(self.result, **self.complete)

        self.assertEqual(artifact["provenance_status"], "complete")
        self.assertEqual(artifact["missing_provenance_fields"], [])
        self.assertEqual(
            artifact["execution_provenance"]["source_revision"],
            self.complete["source_revision"],
        )

    def test_artifact_fingerprint_is_stable_for_identical_inputs(self):
        first = build_evaluation_artifact(self.result, **self.complete)
        second = build_evaluation_artifact(self.result, **self.complete)

        self.assertEqual(first["artifact_fingerprint"], second["artifact_fingerprint"])
        self.assertEqual(first["artifact_fingerprint"]["algorithm"], "sha256")
        self.assertEqual(len(first["artifact_fingerprint"]["value"]), 64)

    def test_artifact_fingerprint_changes_when_revision_changes(self):
        first = build_evaluation_artifact(self.result, **self.complete)
        changed = dict(self.complete, source_revision="d" * 40)
        second = build_evaluation_artifact(self.result, **changed)

        self.assertNotEqual(
            first["artifact_fingerprint"]["value"],
            second["artifact_fingerprint"]["value"],
        )

    def test_artifact_references_all_three_existing_fingerprints(self):
        artifact = build_evaluation_artifact(self.result)

        self.assertEqual(
            artifact["dataset_fingerprint"], self.result["dataset_fingerprint"]["value"]
        )
        self.assertEqual(
            artifact["evaluation_fingerprint"],
            self.result["evaluation_fingerprint"]["value"],
        )
        self.assertEqual(
            artifact["result_fingerprint"], self.result["result_fingerprint"]["value"]
        )

    def test_invalid_revision_is_rejected(self):
        with self.assertRaises(EvaluationArtifactError):
            build_evaluation_artifact(self.result, source_revision="not-a-commit")

    def test_invalid_dependency_digest_is_rejected(self):
        with self.assertRaises(EvaluationArtifactError):
            build_evaluation_artifact(self.result, dependency_lock_sha256="abc123")

    def test_invalid_runtime_version_is_rejected(self):
        with self.assertRaises(EvaluationArtifactError):
            build_evaluation_artifact(self.result, runtime_python="latest")

    def test_invalid_image_digest_is_rejected(self):
        with self.assertRaises(EvaluationArtifactError):
            build_evaluation_artifact(
                self.result, container_image_digest="sha256:latest"
            )

    def test_missing_or_malformed_result_fingerprint_is_rejected(self):
        invalid = dict(self.result)
        invalid.pop("result_fingerprint")
        with self.assertRaises(EvaluationArtifactError):
            build_evaluation_artifact(invalid)


if __name__ == "__main__":
    unittest.main()
