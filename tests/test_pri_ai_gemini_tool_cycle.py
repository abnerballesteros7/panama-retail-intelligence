"""Offline tests for the complete Gemini function-calling cycle in PRI AI."""
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from src.pri_ai_core import orchestrator
from src.pri_ai_core.tools import ToolExecutionError


class FakeContent:
    def __init__(self, role, parts):
        self.role = role
        self.parts = parts


class FakePart:
    @staticmethod
    def from_text(text):
        return SimpleNamespace(text=text, kind="text")

    @staticmethod
    def from_function_response(name, response):
        return SimpleNamespace(name=name, response=response, kind="function_response")


class FakeFunctionDeclaration:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeTool:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeGenerateContentConfig:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeHttpOptions:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeHttpRetryOptions:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class GeminiToolCycleTests(unittest.TestCase):
    def setUp(self):
        self.supabase = object()
        self.function_response_content = SimpleNamespace(
            role="model",
            parts=[SimpleNamespace(text="I will check the sales summary.")],
        )
        self.types = SimpleNamespace(
            Content=FakeContent,
            Part=FakePart,
            FunctionDeclaration=FakeFunctionDeclaration,
            Tool=FakeTool,
            GenerateContentConfig=FakeGenerateContentConfig,
            HttpOptions=FakeHttpOptions,
            HttpRetryOptions=FakeHttpRetryOptions,
        )
        self.client = MagicMock()
        self.client.models.generate_content = MagicMock()
        self.client.close = MagicMock()
        self.genai_module = SimpleNamespace(
            Client=MagicMock(return_value=self.client)
        )
        self.google_module = types.ModuleType("google")
        self.google_module.__path__ = []
        self.google_genai_module = types.ModuleType("google.genai")
        self.google_genai_module.Client = self.genai_module.Client
        self.google_genai_module.types = self.types
        self.modules_patch = patch.dict(
            sys.modules,
            {
                "google": self.google_module,
                "google.genai": self.google_genai_module,
            },
        )
        self.modules_patch.start()
        self.addCleanup(self.modules_patch.stop)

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
                        "additionalProperties": False,
                    },
                },
            }],
        }

    @staticmethod
    def function_call(name="get_sales_summary", args=None):
        return SimpleNamespace(name=name, args=args or {"branch_id": 11})

    @staticmethod
    def response(calls=None, text=None, content=None, usage_metadata=None):
        return SimpleNamespace(
            function_calls=calls or [],
            text=text,
            usage_metadata=usage_metadata,
            candidates=[SimpleNamespace(content=content)] if content is not None else [],
        )

    def test_complete_tool_cycle_executes_tool_returns_result_and_final_text(self):
        tool_result = {
            "ok": True,
            "tool": "get_sales_summary",
            "result": {"sales_amount": 125.5, "currency": "USD"},
        }
        self.client.models.generate_content.side_effect = [
            self.response(
                [self.function_call()],
                content=self.function_response_content,
            ),
            self.response(text="Las ventas suman 125.50 USD."),
        ]

        with patch(
            "src.pri_ai_core.orchestrator.execute_tool",
            return_value=tool_result,
        ) as execute:
            reply = orchestrator._run_gemini(
                self.supabase, self.request, "test-key", "test-model"
            )

        self.assertEqual(reply, "Las ventas suman 125.50 USD.")
        execute.assert_called_once_with(
            self.supabase, "get_sales_summary", {"branch_id": 11}
        )
        self.assertEqual(self.client.models.generate_content.call_count, 2)

        second_contents = self.client.models.generate_content.call_args_list[1].kwargs["contents"]
        self.assertEqual(second_contents[-1].role, "user")
        function_part = second_contents[-1].parts[0]
        self.assertEqual(function_part.kind, "function_response")
        self.assertEqual(function_part.name, "get_sales_summary")
        self.assertEqual(function_part.response, {"result": tool_result})
        self.client.close.assert_called_once()

    def test_tool_cycle_aggregates_each_provider_round_usage(self):
        usage_tracker = {
            "events": [],
            "unknown_responses": 0,
            "unknown_attempts": 0,
        }
        first_usage = SimpleNamespace(
            prompt_token_count=100,
            candidates_token_count=10,
            total_token_count=110,
        )
        second_usage = SimpleNamespace(
            prompt_token_count=140,
            candidates_token_count=20,
            total_token_count=160,
        )
        self.client.models.generate_content.side_effect = [
            self.response(
                [self.function_call()],
                content=self.function_response_content,
                usage_metadata=first_usage,
            ),
            self.response(
                text="Las ventas están resumidas.",
                usage_metadata=second_usage,
            ),
        ]

        with patch(
            "src.pri_ai_core.orchestrator.execute_tool",
            return_value={"ok": True, "result": {"sales_amount": 125.5}},
        ):
            reply = orchestrator._run_gemini(
                self.supabase, self.request, "test-key", "test-model",
                usage_tracker=usage_tracker,
            )

        self.assertEqual(reply, "Las ventas están resumidas.")
        self.assertEqual(len(usage_tracker["events"]), 2)
        self.assertEqual(
            sum(item.prompt_tokens for item in usage_tracker["events"]),
            240,
        )
        self.assertEqual(
            sum(item.total_tokens for item in usage_tracker["events"]),
            270,
        )
        self.assertEqual(usage_tracker["unknown_responses"], 0)
        self.assertEqual(usage_tracker["unknown_attempts"], 0)

    def test_consolidated_sales_analysis_uses_one_bounded_tool_call(self):
        self.client.models.generate_content.side_effect = [
            self.response(
                [self.function_call(
                    name="get_consolidated_sales_analysis",
                    args={
                        "start_date": "2026-09-01",
                        "end_date": "2026-11-30",
                    },
                )],
                content=self.function_response_content,
            ),
            self.response(
                text="El consolidado observado suma 125.50 USD en las sucursales consultadas."
            ),
        ]
        self.request["tool_definitions"] = [{
            "type": "function",
            "function": {
                "name": "get_consolidated_sales_analysis",
                "description": "Consolida ventas en sucursales autorizadas.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "start_date": {"type": "string"},
                        "end_date": {"type": "string"},
                    },
                    "required": ["start_date", "end_date"],
                    "additionalProperties": False,
                },
            },
        }]

        with patch(
            "src.pri_ai_core.orchestrator.execute_tool",
            return_value={
                "ok": True,
                "tool": "get_consolidated_sales_analysis",
                "result": {
                    "status": "complete",
                    "totals": {
                        "sales_amount": 125.5,
                        "currency": "USD",
                    },
                },
            },
        ) as execute:
            reply = orchestrator._run_gemini(
                self.supabase, self.request, "test-key", "test-model"
            )

        self.assertIn("125.50 USD", reply)
        execute.assert_called_once_with(
            self.supabase,
            "get_consolidated_sales_analysis",
            {
                "start_date": "2026-09-01",
                "end_date": "2026-11-30",
            },
        )
        self.assertEqual(self.client.models.generate_content.call_count, 2)
        self.client.close.assert_called_once()

    def test_tool_authorization_error_is_returned_to_model_as_error(self):
        self.client.models.generate_content.side_effect = [
            self.response(
                [self.function_call()],
                content=self.function_response_content,
            ),
            self.response(text="No tienes acceso a esa sucursal."),
        ]

        with patch(
            "src.pri_ai_core.orchestrator.execute_tool",
            side_effect=PermissionError("No tienes acceso."),
        ):
            reply = orchestrator._run_gemini(
                self.supabase, self.request, "test-key", "test-model"
            )

        self.assertEqual(reply, "No tienes acceso a esa sucursal.")
        second_contents = self.client.models.generate_content.call_args_list[1].kwargs["contents"]
        self.assertEqual(
            second_contents[-1].parts[0].response,
            {"result": {"error": "No tienes acceso."}},
        )

    def test_tool_call_limit_is_enforced(self):
        calls = [self.function_call() for _ in range(orchestrator.MAX_TOOL_CALLS + 1)]
        self.client.models.generate_content.side_effect = [
            self.response(calls, content=self.function_response_content),
            self.response(text="Consulta limitada."),
        ]

        with patch(
            "src.pri_ai_core.orchestrator.execute_tool",
            return_value={"ok": True},
        ) as execute:
            reply = orchestrator._run_gemini(
                self.supabase, self.request, "test-key", "test-model"
            )

        self.assertEqual(reply, "Consulta limitada.")
        self.assertEqual(execute.call_count, orchestrator.MAX_TOOL_CALLS)
        second_contents = self.client.models.generate_content.call_args_list[1].kwargs["contents"]
        last_result = second_contents[-1].parts[-1].response["result"]
        self.assertEqual(
            last_result,
            {"error": "Se alcanzó el límite de consultas de esta respuesta."},
        )

    def test_model_round_limit_uses_one_final_synthesis_without_tools(self):
        usage_tracker = {
            "events": [],
            "unknown_responses": 0,
            "unknown_attempts": 0,
        }
        def usage(prompt, output):
            return SimpleNamespace(
                prompt_token_count=prompt,
                candidates_token_count=output,
                total_token_count=prompt + output,
            )

        self.client.models.generate_content.side_effect = [
            self.response(
                [self.function_call()],
                content=self.function_response_content,
                usage_metadata=usage(100, 10),
            )
            for _ in range(orchestrator.MAX_MODEL_ROUNDS)
        ] + [
            self.response(
                text="Con los resultados obtenidos, este es el resumen.",
                usage_metadata=usage(200, 20),
            )
        ]

        with patch(
            "src.pri_ai_core.orchestrator.execute_tool",
            return_value={"ok": True, "result": {"sales_amount": 125.5}},
        ) as execute:
            reply = orchestrator._run_gemini(
                self.supabase, self.request, "test-key", "test-model",
                usage_tracker=usage_tracker,
            )

        self.assertEqual(
            reply,
            "Con los resultados obtenidos, este es el resumen.",
        )
        self.assertEqual(len(usage_tracker["events"]), orchestrator.MAX_MODEL_ROUNDS + 1)
        self.assertEqual(
            sum(item.total_tokens for item in usage_tracker["events"]),
            orchestrator.MAX_MODEL_ROUNDS * 110 + 220,
        )
        self.assertEqual(execute.call_count, orchestrator.MAX_MODEL_ROUNDS)
        self.assertEqual(
            self.client.models.generate_content.call_count,
            orchestrator.MAX_MODEL_ROUNDS + 1,
        )
        final_config = self.client.models.generate_content.call_args.kwargs["config"]
        self.assertIsNone(final_config.kwargs["tools"])
        self.assertIn("No solicites ni intentes ejecutar más herramientas", final_config.kwargs["system_instruction"])
        self.client.close.assert_called_once()

    def test_final_synthesis_cannot_start_another_tool_cycle(self):
        self.client.models.generate_content.side_effect = [
            self.response(
                [self.function_call()],
                content=self.function_response_content,
            )
            for _ in range(orchestrator.MAX_MODEL_ROUNDS)
        ] + [
            self.response(
                [self.function_call()],
                content=self.function_response_content,
            )
        ]

        with patch(
            "src.pri_ai_core.orchestrator.execute_tool",
            return_value={"ok": True},
        ) as execute:
            with self.assertRaises(orchestrator.OrchestrationError) as raised:
                orchestrator._run_gemini(
                    self.supabase, self.request, "test-key", "test-model"
                )

        self.assertIn("límite seguro de consultas", str(raised.exception))
        self.assertEqual(execute.call_count, orchestrator.MAX_MODEL_ROUNDS)
        self.assertEqual(
            self.client.models.generate_content.call_count,
            orchestrator.MAX_MODEL_ROUNDS + 1,
        )
        self.client.close.assert_called_once()

    def test_invalid_function_call_without_name_is_not_executed(self):
        invalid_call = SimpleNamespace(name=None, args={})
        self.client.models.generate_content.return_value = self.response(
            [invalid_call],
            content=self.function_response_content,
        )

        with patch(
            "src.pri_ai_core.orchestrator.execute_tool"
        ) as execute:
            with self.assertRaises(orchestrator.OrchestrationError):
                orchestrator._run_gemini(
                    self.supabase, self.request, "test-key", "test-model"
                )

        execute.assert_not_called()
        self.client.close.assert_called_once()



class GeminiProviderResilienceTests(unittest.TestCase):
    """Offline tests for malformed provider output and quota/provider failures."""

    def setUp(self):
        GeminiToolCycleTests.setUp(self)

    function_call = staticmethod(GeminiToolCycleTests.function_call)
    response = staticmethod(GeminiToolCycleTests.response)

    def test_non_dict_tool_arguments_are_rejected_by_backend(self):
        malformed_call = self.function_call(args=["not", "an", "object"])
        self.client.models.generate_content.side_effect = [
            self.response([malformed_call], content=self.function_response_content),
            self.response(text="No pude validar los argumentos de la consulta."),
        ]

        with patch(
            "src.pri_ai_core.orchestrator.execute_tool",
            side_effect=ToolExecutionError(
                "Los argumentos de la herramienta no son válidos."
            ),
        ) as execute:
            reply = orchestrator._run_gemini(
                self.supabase, self.request, "test-key", "test-model"
            )

        self.assertIn("validar", reply)
        execute.assert_called_once_with(
            self.supabase, "get_sales_summary", ["not", "an", "object"]
        )
        self.client.close.assert_called_once()

    def test_empty_model_text_raises_safe_orchestration_error(self):
        self.client.models.generate_content.return_value = self.response(text="   ")

        with self.assertRaises(orchestrator.OrchestrationError) as raised:
            orchestrator._run_gemini(
                self.supabase, self.request, "test-key", "test-model"
            )

        self.assertIn("no devolvió una respuesta de texto", str(raised.exception))
        self.client.close.assert_called_once()

    def test_provider_failure_after_tool_execution_is_normalized_and_client_closed(self):
        provider_error = RuntimeError("provider unavailable")
        provider_error.status_code = 503
        self.client.models.generate_content.side_effect = [
            self.response([self.function_call()], content=self.function_response_content),
            provider_error,
        ]

        with patch(
            "src.pri_ai_core.orchestrator.execute_tool",
            return_value={"ok": True, "result": {"count": 1}},
        ) as execute:
            with self.assertRaises(orchestrator.GeminiServiceError) as raised:
                orchestrator._run_gemini(
                    self.supabase, self.request, "test-key", "test-model"
                )

        self.assertEqual(raised.exception.status_code, 503)
        self.assertIn("problema temporal", str(raised.exception))
        execute.assert_called_once()
        self.client.close.assert_called_once()

    def test_quota_429_is_reported_without_internal_retry(self):
        quota_error = RuntimeError("quota exhausted")
        quota_error.status_code = 429
        self.client.models.generate_content.side_effect = quota_error

        with self.assertRaises(orchestrator.GeminiServiceError) as raised:
            orchestrator._run_gemini(
                self.supabase, self.request, "test-key", "test-model"
            )

        self.assertEqual(raised.exception.status_code, 429)
        self.assertIn("límite de uso o cuota", str(raised.exception))
        self.assertEqual(self.client.models.generate_content.call_count, 1)
        client_kwargs = self.genai_module.Client.call_args.kwargs
        retry_options = client_kwargs["http_options"].kwargs["retry_options"]
        self.assertEqual(retry_options.kwargs["attempts"], 1)
        self.client.close.assert_called_once()

    def test_missing_response_object_is_normalized_and_client_closed(self):
        self.client.models.generate_content.return_value = None

        with self.assertRaises(orchestrator.GeminiServiceError) as raised:
            orchestrator._run_gemini(
                self.supabase, self.request, "test-key", "test-model"
            )

        self.assertIn("Gemini no pudo completar", str(raised.exception))
        self.client.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
