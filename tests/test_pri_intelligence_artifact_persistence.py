"""Tests for the authenticated evaluation-artifact persistence adapter."""
import unittest
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

from src.pri_intelligence.forecasting import forecast_product_demand
from src.pri_intelligence.persistence import (
    EvaluationArtifactPersistenceError,
    persist_evaluation_artifact,
)


def daily_rows(days=56, branch_id=11, product_id=101):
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


class EvaluationArtifactPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.result = forecast_product_demand(daily_rows())
        self.supabase = Mock()
        self.supabase.rpc.return_value.execute.return_value = SimpleNamespace(
            data=123
        )

    def test_persists_through_authenticated_rpc_with_minimum_arguments(self):
        artifact_id = persist_evaluation_artifact(
            self.supabase,
            branch_id=11,
            product_id=101,
            result=self.result,
        )

        self.assertEqual(artifact_id, 123)
        self.supabase.rpc.assert_called_once()
        name, params = self.supabase.rpc.call_args.args
        self.assertEqual(name, "persist_intelligence_evaluation_artifact")
        self.assertEqual(
            set(params),
            {
                "p_supermarket_id",
                "p_product_id",
                "p_artifact",
                "p_selected_model",
                "p_horizon_days",
                "p_metrics",
            },
        )
        self.assertEqual(params["p_supermarket_id"], 11)
        self.assertEqual(params["p_product_id"], 101)
        self.assertEqual(params["p_horizon_days"], 7)
        self.assertEqual(params["p_artifact"]["provenance_status"], "partial")
        self.assertEqual(
            params["p_metrics"]["mae"],
            self.result["backtest"]["final_holdout"]["models"][
                self.result["selected_model"]
            ]["mae"],
        )

    def test_accepts_explicit_provenance_without_inventing_values(self):
        artifact_id = persist_evaluation_artifact(
            self.supabase,
            branch_id=11,
            product_id=101,
            result=self.result,
            source_revision="a" * 40,
            dependency_lock_sha256="b" * 64,
            runtime_python="3.14.10",
            container_image_digest="sha256:" + "c" * 64,
        )

        self.assertEqual(artifact_id, 123)
        params = self.supabase.rpc.call_args.args[1]
        self.assertEqual(params["p_artifact"]["provenance_status"], "complete")

    def test_rejects_branch_mismatch_before_rpc(self):
        with self.assertRaises(EvaluationArtifactPersistenceError):
            persist_evaluation_artifact(
                self.supabase,
                branch_id=12,
                product_id=101,
                result=self.result,
            )
        self.supabase.rpc.assert_not_called()

    def test_rejects_product_mismatch_before_rpc(self):
        with self.assertRaises(EvaluationArtifactPersistenceError):
            persist_evaluation_artifact(
                self.supabase,
                branch_id=11,
                product_id=102,
                result=self.result,
            )
        self.supabase.rpc.assert_not_called()

    def test_rejects_non_experimental_result(self):
        invalid = dict(self.result, status="approved_forecast")
        with self.assertRaises(EvaluationArtifactPersistenceError):
            persist_evaluation_artifact(
                self.supabase,
                branch_id=11,
                product_id=101,
                result=invalid,
            )
        self.supabase.rpc.assert_not_called()

    def test_rejects_invalid_branch_identifier(self):
        with self.assertRaises(EvaluationArtifactPersistenceError):
            persist_evaluation_artifact(
                self.supabase,
                branch_id=True,
                product_id=101,
                result=self.result,
            )
        self.supabase.rpc.assert_not_called()

    def test_rejects_non_allowlisted_model(self):
        invalid = dict(self.result, selected_model="arbitrary_model")
        with self.assertRaises(EvaluationArtifactPersistenceError):
            persist_evaluation_artifact(
                self.supabase,
                branch_id=11,
                product_id=101,
                result=invalid,
            )
        self.supabase.rpc.assert_not_called()

    def test_rejects_invalid_horizon(self):
        invalid = dict(self.result, horizon_days=30)
        with self.assertRaises(EvaluationArtifactPersistenceError):
            persist_evaluation_artifact(
                self.supabase,
                branch_id=11,
                product_id=101,
                result=invalid,
            )
        self.supabase.rpc.assert_not_called()

    def test_rejects_malformed_metrics(self):
        invalid = dict(self.result)
        invalid["backtest"] = {
            "final_holdout": {
                "models": {
                    self.result["selected_model"]: {
                        "mae": float("nan"),
                        "wape": 0.1,
                        "bias_units_per_day": 0,
                        "bias_pct": 0.0,
                        "observations": 7,
                    }
                }
            }
        }
        with self.assertRaises(EvaluationArtifactPersistenceError):
            persist_evaluation_artifact(
                self.supabase,
                branch_id=11,
                product_id=101,
                result=invalid,
            )
        self.supabase.rpc.assert_not_called()

    def test_does_not_accept_organization_or_actor_overrides(self):
        with self.assertRaises(TypeError):
            persist_evaluation_artifact(
                self.supabase,
                branch_id=11,
                product_id=101,
                result=self.result,
                organization_id=999,
            )
        with self.assertRaises(TypeError):
            persist_evaluation_artifact(
                self.supabase,
                branch_id=11,
                product_id=101,
                result=self.result,
                created_by="forged-user",
            )
        self.supabase.rpc.assert_not_called()

    def test_wraps_rpc_failures_without_exposing_database_details(self):
        self.supabase.rpc.return_value.execute.side_effect = RuntimeError(
            "sensitive database detail"
        )
        with self.assertRaisesRegex(
            EvaluationArtifactPersistenceError,
            "Supabase rechazó o no pudo completar",
        ):
            persist_evaluation_artifact(
                self.supabase,
                branch_id=11,
                product_id=101,
                result=self.result,
            )

    def test_rejects_invalid_rpc_response(self):
        self.supabase.rpc.return_value.execute.return_value = SimpleNamespace(
            data="not-an-id"
        )
        with self.assertRaises(EvaluationArtifactPersistenceError):
            persist_evaluation_artifact(
                self.supabase,
                branch_id=11,
                product_id=101,
                result=self.result,
            )


if __name__ == "__main__":
    unittest.main()
