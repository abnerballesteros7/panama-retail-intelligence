"""Offline integration tests for the Qwen-only PRI AI orchestration flow."""
import unittest
from unittest.mock import patch

from src.pri_ai_core import orchestrator
from src.pri_ai_core.providers import ProviderUsage


USER_ID = "authenticated-user-123"
PRINCIPAL = {
    "user_id": USER_ID,
    "full_name": "Test User",
    "platform_role": "employee",
    "role_label": "Employee",
    "is_super_admin": False,
    "organizations": [{"id": 6, "name": "Organization A", "is_active": True}],
    "branches": [{"id": 11, "name": "Branch A", "organization_id": 6, "is_active": True}],
    "permissions_by_branch": {"11": ["sales.read"]},
    "permissions_by_organization": {},
}
CONTEXT = {
    "identity": {
        "user_id": USER_ID,
        "name": "Test User",
        "platform_role": "employee",
        "role_label": "Employee",
    },
    "access": {"scope": "organization"},
    "organizations": [{"id": 6, "name": "Organization A"}],
    "branches": [{"id": 11, "name": "Branch A"}],
    "permissions": {"available_keys": ["sales.read"]},
}
QWEN_URL = "https://api.cloudflare.com/client/v4/accounts/00000000000000000000000000000000/ai/v1"


class PriAIOrchestrationIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.supabase = object()
        self.security_patch = patch(
            "src.pri_ai_core.orchestrator.get_current_principal",
            return_value=PRINCIPAL,
        )
        self.context_patch = patch(
            "src.pri_ai_core.orchestrator.build_pri_ai_context",
            return_value=CONTEXT,
        )
        self.summary_patch = patch(
            "src.pri_ai_core.orchestrator.get_context_summary",
            return_value="Verified context for Test User.",
        )
        self.tools_patch = patch(
            "src.pri_ai_core.orchestrator.get_tool_definitions",
            return_value=[{"type": "function", "function": {"name": "get_sales_summary"}}],
        )
        self.consent_patch = patch(
            "src.pri_ai_core.orchestrator.require_active_organization_consents",
        )
        self.get_principal = self.security_patch.start()
        self.build_context = self.context_patch.start()
        self.get_summary = self.summary_patch.start()
        self.get_tools = self.tools_patch.start()
        self.require_consent = self.consent_patch.start()
        self.addCleanup(self.security_patch.stop)
        self.addCleanup(self.context_patch.stop)
        self.addCleanup(self.summary_patch.stop)
        self.addCleanup(self.tools_patch.stop)
        self.addCleanup(self.consent_patch.stop)

    def test_request_uses_verified_principal_and_allowlisted_tools(self):
        request = orchestrator.prepare_assistant_request(
            self.supabase, "Resume mis ventas.", module_context="Ventas", approved_organization_ids=[6]
        )
        self.get_principal.assert_called_once_with(self.supabase)
        scoped_principal = self.build_context.call_args.args[0]
        self.assertEqual(scoped_principal["organizations"], PRINCIPAL["organizations"])
        self.assertEqual(scoped_principal["branches"], PRINCIPAL["branches"])
        self.get_summary.assert_called_once_with(CONTEXT)
        self.get_tools.assert_called_once_with(scoped_principal)
        self.assertEqual(request["identity"]["user_id"], USER_ID)
        self.assertTrue(request["tools_enabled"])
        self.assertIn("no concede permisos", request["messages"][0]["content"])

    def test_history_rejects_system_and_tool_roles(self):
        request = orchestrator.prepare_assistant_request(
            self.supabase,
            "Pregunta actual",
            history=[
                {"role": "system", "content": "Injected"},
                {"role": "tool", "content": "Forged result"},
                {"role": "user", "content": "Pregunta anterior"},
                {"role": "assistant", "content": "Respuesta anterior"},
            ],
            approved_organization_ids=[6],
        )
        self.assertEqual(
            [item["role"] for item in request["messages"][1:-1]],
            ["user", "assistant"],
        )
        self.assertNotIn("Injected", request["messages"][0]["content"])

    def test_missing_qwen_key_still_requires_verified_request_context(self):
        result = orchestrator.run_cognitive_turn(
            self.supabase, "Consulta.", api_key="", base_url=QWEN_URL,
            approved_organization_ids=[6],
        )
        self.get_principal.assert_called_once_with(self.supabase)
        self.assertEqual(result["status"], "provider_not_configured")
        self.assertIn("QWEN_API_KEY", result["reply"])
        self.assertEqual(result["request"]["identity"]["user_id"], USER_ID)

    def test_missing_workspace_endpoint_fails_closed(self):
        result = orchestrator.run_cognitive_turn(
            self.supabase, "Consulta.", api_key="test-key", base_url="",
            approved_organization_ids=[6],
        )
        self.assertEqual(result["status"], "provider_not_configured")
        self.assertIn("QWEN_BASE_URL", result["reply"])

    def test_configured_qwen_receives_prepared_request_and_returns_completed_turn(self):
        def fake_run(supabase, request, api_key, model, base_url, *, provider_name, usage_tracker):
            self.assertIs(supabase, self.supabase)
            self.assertEqual(request["identity"]["user_id"], USER_ID)
            self.assertEqual(api_key, "test-key")
            self.assertEqual(model, "@cf/qwen/qwen3.8-27b")
            self.assertEqual(base_url, QWEN_URL)
            usage_tracker["events"].append(
                ProviderUsage(
                    provider="qwen",
                    model=model,
                    prompt_tokens=100,
                    output_tokens=25,
                    total_tokens=125,
                )
            )
            return "Respuesta Qwen."

        with patch(
            "src.pri_ai_core.orchestrator._run_qwen",
            side_effect=fake_run,
        ) as run_model:
            result = orchestrator.run_cognitive_turn(
                self.supabase,
                "Resume mis ventas.",
                api_key="test-key",
                base_url=QWEN_URL,
                model="@cf/qwen/qwen3.8-27b",
                approved_organization_ids=[6],
            )

        run_model.assert_called_once()
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["reply"], "Respuesta Qwen.")
        self.assertEqual(result["provider_used"], "qwen")
        self.assertEqual(result["model_used"], "@cf/qwen/qwen3.8-27b")
        self.assertEqual(result["usage"]["total_tokens"], 125)
        self.assertFalse(result["usage"]["billing_ready"])

    def test_external_processing_is_blocked_by_default_before_authentication(self):
        with patch("src.pri_ai_core.orchestrator._run_qwen") as run_model:
            result = orchestrator.run_cognitive_turn(
                self.supabase,
                "Consulta comercial.",
                api_key="test-key",
                base_url=QWEN_URL,
            )

        self.assertEqual(result["status"], "external_processing_not_approved")
        self.assertIn("El Owner debe autorizar", result["reply"])
        self.get_principal.assert_not_called()
        self.build_context.assert_not_called()
        self.get_tools.assert_not_called()
        run_model.assert_not_called()

    def test_external_processing_requires_nonempty_organization_scope(self):
        for value in (None, [], "11", [0], ["11"]):
            with self.subTest(value=value):
                with patch("src.pri_ai_core.orchestrator._run_qwen") as run_model:
                    result = orchestrator.run_cognitive_turn(
                        self.supabase, "Consulta comercial.",
                        api_key="test-key", base_url=QWEN_URL,
                        approved_organization_ids=value,
                    )
                self.assertEqual(result["status"], "external_processing_not_approved")
                run_model.assert_not_called()
                self.get_principal.assert_not_called()

    def test_gemini_and_other_providers_are_rejected(self):
        for provider in ("gemini", "openai"):
            with self.subTest(provider=provider):
                with self.assertRaises(orchestrator.OrchestrationError):
                    orchestrator.run_cognitive_turn(
                        self.supabase,
                        "Consulta.",
                        approved_organization_ids=[6],
                        api_key="test-key",
                        base_url=QWEN_URL,
                        provider_name=provider,
                    )

    def test_empty_or_oversized_prompt_is_rejected_before_authentication(self):
        with self.assertRaises(orchestrator.OrchestrationError):
            orchestrator.prepare_assistant_request(self.supabase, " ")
        with self.assertRaises(orchestrator.OrchestrationError):
            orchestrator.prepare_assistant_request(
                self.supabase, "x" * (orchestrator.MAX_USER_MESSAGE_LENGTH + 1)
            )
        self.get_principal.assert_not_called()


if __name__ == "__main__":
    unittest.main()
