# Security scanner fixture: test-key is a deliberately fake value, not a credential.
# The repository Gitleaks configuration allowlists only this exact test fixture.
# Keep this placeholder confined to the unit-test fixture.
"""Offline tests for the complete Qwen tool-calling cycle in PRI AI."""
import unittest
from unittest.mock import Mock, patch

from src.pri_ai_core import orchestrator
from src.pri_ai_core.providers import ProviderResponse, ProviderToolCall


class FakeQwenProvider:
    provider_name = "qwen"

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.closed = False

    def generate(self, request):
        self.requests.append(request)
        return self.responses.pop(0)

    def close(self):
        self.closed = True


class QwenToolCycleTests(unittest.TestCase):
    def setUp(self):
        self.supabase = object()
        self.request = {
            "messages": [
                {"role": "system", "content": "Verified system instructions."},
                {"role": "user", "content": "Resume mis ventas."},
            ],
            "tool_definitions": [{
                "type": "function",
                "function": {
                    "name": "get_sales_summary",
                    "description": "Read authorized sales.",
                    "parameters": {
                        "type": "object",
                        "properties": {"branch_id": {"type": "integer"}},
                        "required": ["branch_id"],
                    },
                },
            }],
        }

    def test_complete_tool_cycle_executes_only_backend_authorized_tool(self):
        provider = FakeQwenProvider([
            ProviderResponse(tool_calls=(
                ProviderToolCall(
                    name="get_sales_summary",
                    arguments={"branch_id": 11},
                    call_id="call-1",
                ),
            )),
            ProviderResponse(text="Las ventas suman 125.50 USD."),
        ])
        result = {
            "ok": True,
            "tool": "get_sales_summary",
            "result": {"sales_amount": 125.5, "currency": "USD"},
        }

        with patch(
            "src.pri_ai_core.orchestrator.create_provider",
            return_value=provider,
        ) as create, patch(
            "src.pri_ai_core.orchestrator.execute_tool",
            return_value=result,
        ) as execute:
            reply = orchestrator._run_qwen(
                self.supabase,
                self.request,
                "test-key",
                "@cf/qwen/qwen3.8-27b",
                "https://api.cloudflare.com/client/v4/accounts/00000000000000000000000000000000/ai/v1",
            )

        self.assertEqual(reply, "Las ventas suman 125.50 USD.")
        create.assert_called_once()
        execute.assert_called_once_with(
            self.supabase, "get_sales_summary", {"branch_id": 11}
        )
        self.assertEqual(len(provider.requests), 2)
        self.assertEqual(provider.requests[1].messages[-1]["role"], "tool")
        self.assertEqual(provider.requests[1].messages[-1]["call_id"], "call-1")
        self.assertEqual(provider.requests[1].messages[-1]["content"], result)
        self.assertTrue(provider.closed)

    def test_permission_failure_is_returned_to_model_as_error(self):
        provider = FakeQwenProvider([
            ProviderResponse(tool_calls=(
                ProviderToolCall("get_sales_summary", {"branch_id": 99}, "call-2"),
            )),
            ProviderResponse(text="No tienes acceso a esa sucursal."),
        ])
        with patch(
            "src.pri_ai_core.orchestrator.create_provider",
            return_value=provider,
        ), patch(
            "src.pri_ai_core.orchestrator.execute_tool",
            side_effect=PermissionError("No tienes acceso."),
        ) as execute:
            reply = orchestrator._run_qwen(
                self.supabase, self.request, "test-key", "@cf/qwen/qwen3.8-27b",
                "https://api.cloudflare.com/client/v4/accounts/00000000000000000000000000000000/ai/v1",
            )
        self.assertEqual(reply, "No tienes acceso a esa sucursal.")
        execute.assert_called_once()
        self.assertEqual(
            provider.requests[1].messages[-1]["content"],
            {"error": "No tienes acceso."},
        )
        self.assertTrue(provider.closed)

    def test_tool_call_limit_is_enforced(self):
        calls = tuple(
            ProviderToolCall("get_sales_summary", {"branch_id": 11}, f"call-{i}")
            for i in range(orchestrator.MAX_TOOL_CALLS + 1)
        )
        provider = FakeQwenProvider([
            ProviderResponse(tool_calls=calls),
            ProviderResponse(text="Consulta limitada."),
        ])
        with patch(
            "src.pri_ai_core.orchestrator.create_provider",
            return_value=provider,
        ), patch(
            "src.pri_ai_core.orchestrator.execute_tool",
            return_value={"ok": True},
        ) as execute:
            reply = orchestrator._run_qwen(
                self.supabase, self.request, "test-key", "@cf/qwen/qwen3.8-27b",
                "https://api.cloudflare.com/client/v4/accounts/00000000000000000000000000000000/ai/v1",
            )
        self.assertEqual(reply, "Consulta limitada.")
        self.assertEqual(execute.call_count, orchestrator.MAX_TOOL_CALLS)
        self.assertEqual(
            provider.requests[1].messages[-1]["content"],
            {"error": "Se alcanzó el límite de consultas de esta respuesta."},
        )
        self.assertTrue(provider.closed)

    def test_provider_error_closes_client_and_preserves_status(self):
        from src.pri_ai_core.providers import ProviderError

        provider = FakeQwenProvider([])
        provider.generate = Mock(side_effect=ProviderError("Cuota agotada.", 429))
        with patch(
            "src.pri_ai_core.orchestrator.create_provider",
            return_value=provider,
        ):
            with self.assertRaises(orchestrator.ProviderServiceError) as raised:
                orchestrator._run_qwen(
                    self.supabase, self.request, "test-key", "@cf/qwen/qwen3.8-27b",
                    "https://api.cloudflare.com/client/v4/accounts/00000000000000000000000000000000/ai/v1",
                )
        self.assertEqual(raised.exception.status_code, 429)
        self.assertTrue(provider.closed)


if __name__ == "__main__":
    unittest.main()
