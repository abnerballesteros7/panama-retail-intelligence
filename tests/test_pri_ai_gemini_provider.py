"""Offline tests for the Gemini SDK adapter in PRI AI.

These tests mock google-genai at the SDK boundary. They validate translation,
provider-state continuity, response normalization, and safe error handling
without making network requests or consuming Gemini quota.
"""
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from src.pri_ai_core.providers import (
    GeminiProvider,
    ProviderError,
    ProviderRequest,
)


class FakeContent:
    def __init__(self, role, parts):
        self.role = role
        self.parts = parts


class FakePart:
    @staticmethod
    def from_text(text):
        return SimpleNamespace(kind="text", text=text)

    @staticmethod
    def from_function_response(name, response):
        return SimpleNamespace(
            kind="function_response",
            name=name,
            response=response,
        )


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


class GeminiProviderAdapterTests(unittest.TestCase):
    def setUp(self):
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
        self.client_factory = MagicMock(return_value=self.client)

        google_module = types.ModuleType("google")
        google_module.__path__ = []
        genai_module = types.ModuleType("google.genai")
        genai_module.Client = self.client_factory
        genai_module.types = self.types

        self.modules_patch = patch.dict(
            sys.modules,
            {"google": google_module, "google.genai": genai_module},
        )
        self.modules_patch.start()
        self.addCleanup(self.modules_patch.stop)

        self.provider = GeminiProvider(
            api_key="test-api-key",
            model="gemini-test-model",
        )
        self.candidate_content = SimpleNamespace(
            role="model",
            parts=[SimpleNamespace(text="I will call the tool.")],
        )

    @staticmethod
    def tool_definition(name="get_sales_summary", parameters=None):
        return {
            "type": "function",
            "function": {
                "name": name,
                "description": "Read authorized sales.",
                "parameters": parameters or {
                    "type": "object",
                    "properties": {"branch_id": {"type": "integer"}},
                    "required": ["branch_id"],
                    "additionalProperties": False,
                },
            },
        }

    @staticmethod
    def sdk_response(*, calls=None, text=None, candidate=None, usage_metadata=None):
        return SimpleNamespace(
            function_calls=list(calls or []),
            text=text,
            usage_metadata=usage_metadata,
            candidates=(
                [SimpleNamespace(content=candidate)]
                if candidate is not None else []
            ),
        )

    def test_generate_translates_request_and_normalizes_function_calls(self):
        self.client.models.generate_content.return_value = self.sdk_response(
            calls=[
                SimpleNamespace(
                    name="get_sales_summary",
                    args={"branch_id": 11},
                    id="call-1",
                )
            ],
            candidate=self.candidate_content,
        )
        request = ProviderRequest(
            system_instruction="Verified system instruction.",
            messages=({"role": "user", "content": "Resume mis ventas."},),
            tools=(self.tool_definition(),),
            temperature=0.15,
            max_output_tokens=700,
        )

        response = self.provider.generate(request)

        self.assertIsNone(response.text)
        self.assertEqual(len(response.tool_calls), 1)
        self.assertEqual(response.tool_calls[0].name, "get_sales_summary")
        self.assertEqual(response.tool_calls[0].arguments, {"branch_id": 11})
        self.assertEqual(response.tool_calls[0].call_id, "call-1")
        self.assertEqual(response.provider_state, (self.candidate_content,))

        self.client_factory.assert_called_once()
        client_options = self.client_factory.call_args.kwargs["http_options"]
        self.assertEqual(client_options.kwargs["timeout"], 12000)
        self.assertEqual(
            client_options.kwargs["retry_options"].kwargs["attempts"], 1
        )

        call = self.client.models.generate_content.call_args
        self.assertEqual(call.kwargs["model"], "gemini-test-model")
        self.assertEqual(call.kwargs["contents"][0].role, "user")
        self.assertEqual(
            call.kwargs["contents"][0].parts[0].text,
            "Resume mis ventas.",
        )
        config = call.kwargs["config"].kwargs
        self.assertEqual(config["system_instruction"], "Verified system instruction.")
        self.assertEqual(config["temperature"], 0.15)
        self.assertEqual(config["max_output_tokens"], 700)

        declaration = config["tools"][0].kwargs["function_declarations"][0]
        self.assertEqual(declaration.kwargs["name"], "get_sales_summary")
        schema = declaration.kwargs["parameters_json_schema"]
        self.assertNotIn("additionalProperties", schema)

    def test_next_round_reuses_candidate_state_and_batches_tool_responses(self):
        first_request = ProviderRequest(
            system_instruction="System.",
            messages=({"role": "user", "content": "Consulta."},),
            tools=(self.tool_definition(),),
        )
        self.client.models.generate_content.return_value = self.sdk_response(
            calls=[
                SimpleNamespace(
                    name="get_sales_summary",
                    args={"branch_id": 11},
                    id="call-1",
                )
            ],
            candidate=self.candidate_content,
        )
        first_response = self.provider.generate(first_request)

        second_request = ProviderRequest(
            system_instruction="System.",
            messages=(
                {"role": "user", "content": "Consulta."},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [{
                        "id": "call-1",
                        "name": "get_sales_summary",
                        "arguments": {"branch_id": 11},
                    }],
                },
                {
                    "role": "tool",
                    "name": "get_sales_summary",
                    "call_id": "call-1",
                    "content": {"total": 125.5},
                },
            ),
            tools=(self.tool_definition(),),
            provider_state=first_response.provider_state,
        )
        self.client.models.generate_content.return_value = self.sdk_response(
            text="Las ventas suman 125.50."
        )

        response = self.provider.generate(second_request)

        self.assertEqual(response.text, "Las ventas suman 125.50.")
        contents = self.client.models.generate_content.call_args.kwargs["contents"]
        self.assertEqual(len(contents), 3)
        self.assertEqual(contents[0].role, "user")
        self.assertIs(contents[1], self.candidate_content)
        self.assertEqual(contents[2].role, "user")
        self.assertEqual(contents[2].parts[0].kind, "function_response")
        self.assertEqual(contents[2].parts[0].name, "get_sales_summary")
        self.assertEqual(
            contents[2].parts[0].response,
            {"result": {"total": 125.5}},
        )

    def test_text_response_is_normalized_and_trimmed(self):
        self.client.models.generate_content.return_value = self.sdk_response(
            text="  Respuesta final.  "
        )

        response = self.provider.generate(
            ProviderRequest(
                system_instruction="System.",
                messages=({"role": "user", "content": "Hola."},),
            )
        )

        self.assertEqual(response.text, "Respuesta final.")
        self.assertEqual(response.tool_calls, ())
        self.assertIsNone(response.provider_state)

    def test_usage_metadata_is_normalized_for_text_and_tool_responses(self):
        metadata = SimpleNamespace(
            prompt_token_count=120,
            candidates_token_count=30,
            cached_content_token_count=20,
            thoughts_token_count=5,
            tool_use_prompt_token_count=7,
            total_token_count=162,
        )
        self.client.models.generate_content.return_value = self.sdk_response(
            text="Respuesta con uso.",
            usage_metadata=metadata,
        )
        text_response = self.provider.generate(
            ProviderRequest(
                system_instruction="System.",
                messages=({"role": "user", "content": "Hola."},),
            )
        )
        self.assertEqual(text_response.usage.provider, "gemini")
        self.assertEqual(text_response.usage.model, "gemini-test-model")
        self.assertEqual(text_response.usage.prompt_tokens, 120)
        self.assertEqual(text_response.usage.output_tokens, 30)
        self.assertEqual(text_response.usage.cached_input_tokens, 20)
        self.assertEqual(text_response.usage.reasoning_tokens, 5)
        self.assertEqual(text_response.usage.tool_input_tokens, 7)
        self.assertEqual(text_response.usage.total_tokens, 162)

        self.client.models.generate_content.return_value = self.sdk_response(
            calls=[SimpleNamespace(name="get_sales_summary", args={"branch_id": 11}, id="call-usage")],
            candidate=self.candidate_content,
            usage_metadata=metadata,
        )
        tool_response = self.provider.generate(
            ProviderRequest(
                system_instruction="System.",
                messages=({"role": "user", "content": "Consulta."},),
                tools=(self.tool_definition(),),
            )
        )
        self.assertEqual(tool_response.usage.total_tokens, 162)

    def test_missing_or_invalid_usage_metadata_is_not_fabricated(self):
        self.client.models.generate_content.return_value = self.sdk_response(text="Sin métricas.")
        response = self.provider.generate(
            ProviderRequest(
                system_instruction="System.",
                messages=({"role": "user", "content": "Hola."},),
            )
        )
        self.assertIsNone(response.usage)

        self.client.models.generate_content.return_value = self.sdk_response(
            text="Métricas inválidas.",
            usage_metadata=SimpleNamespace(
                prompt_token_count=-1,
                candidates_token_count=True,
                total_token_count="unknown",
            ),
        )
        invalid = self.provider.generate(
            ProviderRequest(
                system_instruction="System.",
                messages=({"role": "user", "content": "Hola."},),
            )
        )
        self.assertIsNone(invalid.usage)

    def test_empty_tool_schema_uses_declaration_without_parameter_schema(self):
        self.client.models.generate_content.return_value = self.sdk_response(
            text="Listo."
        )
        request = ProviderRequest(
            system_instruction="System.",
            messages=({"role": "user", "content": "Estado."},),
            tools=(self.tool_definition(
                name="get_access_summary",
                parameters={"type": "object", "properties": {}, "required": []},
            ),),
        )

        self.provider.generate(request)

        config = self.client.models.generate_content.call_args.kwargs["config"].kwargs
        declaration = config["tools"][0].kwargs["function_declarations"][0]
        self.assertEqual(declaration.kwargs["name"], "get_access_summary")
        self.assertNotIn("parameters_json_schema", declaration.kwargs)

    def test_function_call_without_candidate_content_is_rejected(self):
        self.client.models.generate_content.return_value = self.sdk_response(
            calls=[SimpleNamespace(name="get_sales_summary", args={})]
        )

        with self.assertRaises(ProviderError) as raised:
            self.provider.generate(
                ProviderRequest(
                    system_instruction="System.",
                    messages=({"role": "user", "content": "Consulta."},),
                )
            )

        self.assertIn("incompleta", str(raised.exception))

    def test_invalid_function_call_name_is_rejected(self):
        self.client.models.generate_content.return_value = self.sdk_response(
            calls=[SimpleNamespace(name=None, args={})],
            candidate=self.candidate_content,
        )

        with self.assertRaises(ProviderError) as raised:
            self.provider.generate(
                ProviderRequest(
                    system_instruction="System.",
                    messages=({"role": "user", "content": "Consulta."},),
                )
            )

        self.assertIn("no válida", str(raised.exception))

    def test_quota_error_is_normalized_and_api_key_is_redacted_from_logs(self):
        quota_error = RuntimeError("request failed with test-api-key")
        quota_error.status_code = 429
        self.client.models.generate_content.side_effect = quota_error

        with self.assertLogs("src.pri_ai_core.providers.gemini", level="ERROR") as logs:
            with self.assertRaises(ProviderError) as raised:
                self.provider.generate(
                    ProviderRequest(
                        system_instruction="System.",
                        messages=({"role": "user", "content": "Hola."},),
                    )
                )

        self.assertEqual(raised.exception.status_code, 429)
        self.assertIn("cuota (429)", str(raised.exception))
        self.assertNotIn("test-api-key", "\n".join(logs.output))
        self.assertIn("[API_KEY_REDACTADA]", "\n".join(logs.output))

    def test_close_is_safe_and_idempotent(self):
        self.client.models.generate_content.return_value = self.sdk_response(
            text="Respuesta."
        )
        self.provider.generate(
            ProviderRequest(
                system_instruction="System.",
                messages=({"role": "user", "content": "Hola."},),
            )
        )

        self.assertIs(self.provider._client, self.client)
        self.provider.close()
        self.provider.close()

        self.client.close.assert_called_once()
        self.assertIsNone(self.provider._client)


if __name__ == "__main__":
    unittest.main()
