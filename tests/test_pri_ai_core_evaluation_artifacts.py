"""PRI AI Core access tests for persisted forecast evaluation evidence."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.pri_ai_core.capabilities import (
    CAPABILITY_REGISTRY,
    CapabilityError,
    execute_capability,
)
from src.pri_ai_core.security import AuthorizationError
from src.pri_ai_core import tools


def principal(read=True):
    permissions = ["intelligence.evaluations.read"] if read else []
    return {
        "user_id": "analyst-1",
        "is_super_admin": False,
        "branches": [
            {
                "id": 11,
                "name": "Sucursal Centro",
                "organization_id": 6,
                "is_active": True,
            }
        ],
        "permissions_by_branch": {"11": permissions},
    }


def artifact_row():
    return {
        "id": 321,
        "supermarket_id": 11,
        "product_id": 101,
        "artifact_schema": "pri_forecast_evaluation_artifact_v1",
        "dataset_fingerprint": "a" * 64,
        "evaluation_fingerprint": "b" * 64,
        "result_fingerprint": "c" * 64,
        "artifact_fingerprint": "d" * 64,
        "selected_model": "seasonal_naive_7",
        "horizon_days": 7,
        "metrics": {
            "mae": 1.2,
            "wape": 0.14,
            "bias_units_per_day": 0.1,
            "bias_pct": 0.01,
            "observations": 7,
        },
        "artifact_payload": {"schema": "pri_forecast_evaluation_artifact_v1"},
        "provenance_status": "partial",
        "identifier_trust": "caller_supplied_not_independently_verified",
        "source_revision": "unknown",
        "dependency_lock_sha256": "unknown",
        "runtime_python": "unknown",
        "container_image_digest": "unknown",
        "created_at": "2026-12-02T04:00:00+00:00",
    }


class ForecastEvaluationCapabilityTests(unittest.TestCase):
    def setUp(self):
        self.supabase = Mock()
        self.supabase.table.return_value.select.return_value.eq.return_value.order.return_value.limit.return_value.execute.return_value = SimpleNamespace(
            data=[artifact_row()]
        )

    def test_capability_is_registered_with_exact_branch_read_permission(self):
        spec = CAPABILITY_REGISTRY.get("read_forecast_evaluation_artifacts")
        self.assertEqual(spec.scope, "branch")
        self.assertEqual(spec.permission, "intelligence.evaluations.read")
        self.assertEqual(spec.required_arguments, ("branch_id",))

    @patch("src.pri_ai_core.capabilities.require_permission")
    @patch(
        "src.pri_ai_core.capabilities.get_current_principal",
        return_value=principal(),
    )
    def test_capability_reads_only_the_requested_branch(
        self, get_principal, require
    ):
        result = execute_capability(
            self.supabase,
            "read_forecast_evaluation_artifacts",
            {"branch_id": 11, "product_id": 101, "limit": 5},
        )

        get_principal.assert_called_once_with(self.supabase)
        require.assert_called_once_with(
            principal(), "intelligence.evaluations.read", branch_id=11
        )
        self.supabase.table.assert_called_once_with(
            "intelligence_evaluation_artifacts"
        )
        self.assertEqual(result["status"], "found")
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["evaluations"][0]["id"], 321)
        self.assertTrue(result["read_only"])

    @patch(
        "src.pri_ai_core.capabilities.get_current_principal",
        return_value=principal(),
    )
    @patch(
        "src.pri_ai_core.capabilities.require_permission",
        side_effect=AuthorizationError("denied"),
    )
    def test_denied_permission_prevents_database_query(self, require, _principal):
        with self.assertRaises(AuthorizationError):
            execute_capability(
                self.supabase,
                "read_forecast_evaluation_artifacts",
                {"branch_id": 11},
            )
        self.supabase.table.assert_not_called()

    @patch(
        "src.pri_ai_core.capabilities.get_current_principal",
        return_value=principal(),
    )
    @patch("src.pri_ai_core.capabilities.require_permission")
    def test_unknown_arguments_are_rejected(self, _require, _principal):
        with self.assertRaises(CapabilityError):
            execute_capability(
                self.supabase,
                "read_forecast_evaluation_artifacts",
                {"branch_id": 11, "organization_id": 6},
            )
        self.supabase.table.assert_not_called()

    @patch(
        "src.pri_ai_core.capabilities.get_current_principal",
        return_value=principal(),
    )
    @patch("src.pri_ai_core.capabilities.require_permission")
    def test_boolean_is_not_accepted_as_branch_identifier(self, _require, _principal):
        with self.assertRaises(CapabilityError):
            execute_capability(
                self.supabase,
                "read_forecast_evaluation_artifacts",
                {"branch_id": True},
            )
        self.supabase.table.assert_not_called()

    def test_model_tool_is_exposed_only_to_roles_with_read_permission(self):
        allowed = tools.get_tool_definitions(principal(read=True))
        denied = tools.get_tool_definitions(principal(read=False))
        allowed_names = {item["function"]["name"] for item in allowed}
        denied_names = {item["function"]["name"] for item in denied}

        self.assertIn("get_forecast_evaluation_artifacts", allowed_names)
        self.assertNotIn("get_forecast_evaluation_artifacts", denied_names)

    @patch(
        "src.pri_ai_core.tools.get_current_principal",
        return_value=principal(),
    )
    @patch(
        "src.pri_ai_core.tools.execute_capability",
        return_value={"status": "no_evaluations", "count": 0, "read_only": True},
    )
    def test_model_tool_delegates_to_registered_capability(
        self, execute, _principal
    ):
        result = tools.execute_tool(
            self.supabase,
            "get_forecast_evaluation_artifacts",
            {"branch_id": 11},
        )

        execute.assert_called_once_with(
            self.supabase,
            "read_forecast_evaluation_artifacts",
            {"branch_id": 11},
        )
        self.assertTrue(result["ok"])
        self.assertTrue(result["result"]["read_only"])

    def test_engine_status_remains_read_only(self):
        status = tools.get_tools_engine_status()
        self.assertEqual(status["database_write_tools"], 0)
        self.assertEqual(status["database_read_tools"], 4)
        self.assertIn(
            "get_forecast_evaluation_artifacts",
            status["registered_tools"],
        )


if __name__ == "__main__":
    unittest.main()
