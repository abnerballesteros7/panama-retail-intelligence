"""Tests for tenant-scoped, read-only forecast evaluation dashboard."""
import unittest
from unittest.mock import patch

from src.forecast_evaluations import (
    authorized_evaluation_branches,
    evaluation_table_rows,
    load_forecast_evaluations,
)
from src.pri_ai_core.security import AuthorizationError


def principal():
    return {
        "is_super_admin": False,
        "branches": [
            {"id": 11, "name": "Sucursal Centro", "is_active": True},
            {"id": 12, "name": "Sucursal Norte", "is_active": True},
            {"id": 13, "name": "Sucursal Inactiva", "is_active": False},
        ],
        "permissions_by_branch": {
            "11": ["intelligence.evaluations.read"],
            "12": ["sales.read"],
            "13": ["intelligence.evaluations.read"],
        },
    }


def selected_branches():
    return [
        {"id": 11, "name": "Sucursal Centro", "is_active": True},
        {"id": 12, "name": "Sucursal Norte", "is_active": True},
        {"id": 13, "name": "Sucursal Inactiva", "is_active": False},
    ]


class AuthorizedEvaluationBranchTests(unittest.TestCase):
    def test_only_active_selected_branches_with_read_permission_are_visible(self):
        allowed = authorized_evaluation_branches(principal(), selected_branches())
        self.assertEqual([item["id"] for item in allowed], [11])

    def test_super_admin_does_not_receive_customer_evaluation_view(self):
        context = principal()
        context["is_super_admin"] = True
        self.assertEqual(
            authorized_evaluation_branches(context, selected_branches()),
            [],
        )


class EvaluationCapabilityLoadingTests(unittest.TestCase):
    @patch(
        "src.forecast_evaluations.execute_capability",
        return_value={"status": "no_evaluations", "evaluations": []},
    )
    def test_read_uses_registered_capability_and_exact_branch(self, execute):
        result = load_forecast_evaluations(
            object(), principal(), branch_id=11, limit=25
        )
        execute.assert_called_once_with(
            execute.call_args.args[0],
            "read_forecast_evaluation_artifacts",
            {"branch_id": 11, "limit": 25},
        )
        self.assertEqual(result["status"], "no_evaluations")

    @patch("src.forecast_evaluations.execute_capability")
    def test_missing_branch_permission_blocks_capability(self, execute):
        with self.assertRaises(AuthorizationError):
            load_forecast_evaluations(
                object(), principal(), branch_id=12
            )
        execute.assert_not_called()

    @patch("src.forecast_evaluations.execute_capability")
    def test_super_admin_is_not_allowed_to_read_customer_artifacts(self, execute):
        context = principal()
        context["is_super_admin"] = True
        with self.assertRaises(AuthorizationError):
            load_forecast_evaluations(object(), context, branch_id=11)
        execute.assert_not_called()

    @patch("src.forecast_evaluations.execute_capability")
    def test_boolean_and_invalid_limit_are_rejected_before_capability(self, execute):
        with self.assertRaises(ValueError):
            load_forecast_evaluations(object(), principal(), branch_id=True)
        with self.assertRaises(ValueError):
            load_forecast_evaluations(object(), principal(), branch_id=11, limit=51)
        execute.assert_not_called()


class EvaluationDisplayIsolationTests(unittest.TestCase):
    def test_table_rows_exclude_any_artifact_from_another_branch(self):
        rows = evaluation_table_rows(
            [
                {
                    "id": 101,
                    "supermarket_id": 11,
                    "product_id": 9001,
                    "selected_model": "seasonal_naive_7",
                    "horizon_days": 7,
                    "metrics": {
                        "mae": 1.2,
                        "wape": 0.14,
                        "bias_units_per_day": 0.1,
                        "bias_pct": 0.01,
                        "observations": 42,
                    },
                    "provenance_status": "partial",
                    "created_at": "2026-12-02T04:00:00+00:00",
                },
                {
                    "id": 202,
                    "supermarket_id": 12,
                    "product_id": 9002,
                    "metrics": {},
                },
            ],
            branch_id=11,
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["ID"], 101)
        self.assertEqual(rows[0]["WAPE"], "14.00%")
        self.assertEqual(rows[0]["Sesgo (%)"], "1.00%")

    def test_non_list_response_is_rejected_as_empty(self):
        self.assertEqual(
            evaluation_table_rows(None, branch_id=11),
            [],
        )

    def test_malformed_metrics_do_not_break_display_normalization(self):
        rows = evaluation_table_rows(
            [{"id": 101, "supermarket_id": 11, "metrics": None}],
            branch_id=11,
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["WAPE"], "—")
        self.assertEqual(rows[0]["Observaciones"], None)


if __name__ == "__main__":
    unittest.main()
