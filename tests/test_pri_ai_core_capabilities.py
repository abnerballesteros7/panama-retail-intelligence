"""Security and contract tests for the PRI AI Core capability registry."""
import unittest
from unittest.mock import patch

from src.pri_ai_core.capabilities import (
    CapabilityError,
    CapabilityRegistry,
    CapabilitySpec,
)
from src.pri_ai_core.security import AuthorizationError


class CapabilityRegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = CapabilityRegistry()
        self.handler_calls = []
        self.principal = {
            "user_id": "user-1",
            "is_super_admin": False,
            "organizations": [{"id": 7}],
            "branches": [{"id": 12}],
        }
        self.handler = lambda **kwargs: self.handler_calls.append(kwargs) or {
            "ok": True
        }
        self.spec = CapabilitySpec(
            name="read_branch_metrics",
            description="Lee métricas autorizadas de una sucursal.",
            scope="branch",
            permission="reports.read",
            handler=self.handler,
            required_arguments=("branch_id", "days"),
            argument_types={"branch_id": "integer", "days": "integer"},
        )
        self.registry.register(self.spec)

    def test_registered_capability_can_be_described_without_handler(self):
        description = self.registry.describe()
        self.assertEqual(len(description), 1)
        self.assertEqual(description[0]["name"], "read_branch_metrics")
        self.assertNotIn("handler", description[0])

    def test_duplicate_registration_is_rejected(self):
        with self.assertRaises(CapabilityError):
            self.registry.register(self.spec)

    def test_unknown_capability_is_rejected(self):
        with self.assertRaises(CapabilityError):
            self.registry.get("run_arbitrary_python")

    def test_extra_arguments_are_rejected(self):
        with self.assertRaises(CapabilityError):
            self.registry.execute(
                object(),
                "read_branch_metrics",
                {"branch_id": 12, "days": 7, "sql": "select *"},
            )

    def test_missing_arguments_are_rejected(self):
        with self.assertRaises(CapabilityError):
            self.registry.execute(
                object(), "read_branch_metrics", {"branch_id": 12}
            )

    def test_boolean_is_not_accepted_as_integer(self):
        with self.assertRaises(CapabilityError):
            self.registry.execute(
                object(),
                "read_branch_metrics",
                {"branch_id": True, "days": 7},
            )

    @patch("src.pri_ai_core.capabilities.require_permission")
    @patch("src.pri_ai_core.capabilities.get_current_principal")
    def test_execution_reauthenticates_and_checks_exact_branch(
        self, get_principal, require
    ):
        get_principal.return_value = self.principal
        result = self.registry.execute(
            object(),
            "read_branch_metrics",
            {"branch_id": 12, "days": 7},
        )
        get_principal.assert_called_once()
        require.assert_called_once_with(
            self.principal, "reports.read", branch_id=12
        )
        self.assertEqual(result, {"ok": True})
        self.assertEqual(len(self.handler_calls), 1)

    @patch("src.pri_ai_core.capabilities.require_permission")
    @patch("src.pri_ai_core.capabilities.get_current_principal")
    def test_denied_permission_never_calls_handler(
        self, get_principal, require
    ):
        get_principal.return_value = self.principal
        require.side_effect = AuthorizationError("denied")
        with self.assertRaises(AuthorizationError):
            self.registry.execute(
                object(),
                "read_branch_metrics",
                {"branch_id": 12, "days": 7},
            )
        self.assertEqual(self.handler_calls, [])

    def test_global_capability_requires_super_admin_guard(self):
        global_registry = CapabilityRegistry()
        global_registry.register(CapabilitySpec(
            name="read_platform_status",
            description="Consulta estado global.",
            scope="global",
            handler=self.handler,
        ))
        with patch(
            "src.pri_ai_core.capabilities.get_current_principal",
            return_value=self.principal,
        ), patch(
            "src.pri_ai_core.capabilities.require_super_admin",
            side_effect=AuthorizationError("denied"),
        ) as require_admin:
            with self.assertRaises(AuthorizationError):
                global_registry.execute(object(), "read_platform_status", {})
        require_admin.assert_called_once_with(self.principal)
        self.assertEqual(self.handler_calls, [])

    def test_invalid_spec_without_permission_is_rejected(self):
        with self.assertRaises(ValueError):
            CapabilitySpec(
                name="bad_scope_capability",
                description="Missing permission.",
                scope="branch",
                handler=self.handler,
            )


if __name__ == "__main__":
    unittest.main()
