"""Offline tests for the provider-neutral PRI AI contracts."""
import unittest
from dataclasses import FrozenInstanceError

from src.pri_ai_core.providers import (
    AIProvider,
    ProviderError,
    ProviderRequest,
    ProviderResponse,
    ProviderToolCall,
    ProviderUsage,
    normalize_usage_metadata,
    summarize_usage,
)


class FakeProvider:
    provider_name = "fake"

    def generate(self, request):
        return ProviderResponse(text="Respuesta de prueba.")


class ProviderContractTests(unittest.TestCase):
    def test_provider_request_has_safe_defaults(self):
        request = ProviderRequest(
            system_instruction="Instrucciones verificadas.",
            messages=({"role": "user", "content": "Hola"},),
        )

        self.assertEqual(request.temperature, 0.2)
        self.assertEqual(request.max_output_tokens, 850)
        self.assertEqual(request.tools, ())
        self.assertEqual(request.messages[0]["role"], "user")

    def test_provider_response_normalizes_text_and_tool_calls(self):
        call = ProviderToolCall(
            name="get_sales_summary",
            arguments={"branch_id": 11},
            call_id="call-1",
        )
        response = ProviderResponse(
            text=None,
            tool_calls=(call,),
        )

        self.assertIsNone(response.text)
        self.assertEqual(response.tool_calls[0].name, "get_sales_summary")
        self.assertEqual(response.tool_calls[0].arguments, {"branch_id": 11})
        self.assertEqual(response.tool_calls[0].call_id, "call-1")

    def test_provider_contract_is_runtime_checkable(self):
        self.assertIsInstance(FakeProvider(), AIProvider)

    def test_provider_error_preserves_normalized_status(self):
        error = ProviderError("Servicio no disponible.", 503)

        self.assertEqual(str(error), "Servicio no disponible.")
        self.assertEqual(error.status_code, 503)

    def test_contract_data_objects_are_immutable(self):
        response = ProviderResponse(text="Listo.")

        with self.assertRaises(FrozenInstanceError):
            response.text = "Modificado."

    def test_qwen_adapter_implements_provider_contract(self):
        from src.pri_ai_core.providers import QwenProvider

        provider = QwenProvider(
            api_key="test-key",
            model="@cf/qwen/qwen3.8-27b",
            base_url="https://api.cloudflare.com/client/v4/accounts/00000000000000000000000000000000/ai/v1",
        )
        self.assertIsInstance(provider, AIProvider)
        self.assertEqual(provider.provider_name, "qwen")
        provider.close()

    def test_provider_state_can_preserve_tool_call_continuity(self):
        state = (object(),)
        request = ProviderRequest(
            system_instruction="Instrucciones.",
            messages=(),
            provider_state=state,
        )
        response = ProviderResponse(provider_state=state)

        self.assertIs(request.provider_state, state)
        self.assertIs(response.provider_state, state)


    def test_usage_normalization_preserves_missing_counters(self):
        usage = normalize_usage_metadata(
            {
                "prompt_token_count": 100,
                "candidates_token_count": 20,
                "total_token_count": 120,
                "cached_content_token_count": None,
                "thoughts_token_count": True,
            },
            provider="qwen",
            model="qwen-test",
        )
        self.assertEqual(usage.prompt_tokens, 100)
        self.assertEqual(usage.output_tokens, 20)
        self.assertEqual(usage.total_tokens, 120)
        self.assertIsNone(usage.cached_input_tokens)
        self.assertIsNone(usage.reasoning_tokens)

    def test_usage_summary_aggregates_multiple_models_and_rounds(self):
        events = [
            ProviderUsage(provider="qwen", model="primary", prompt_tokens=100, output_tokens=20, total_tokens=120),
            ProviderUsage(provider="qwen", model="fallback", prompt_tokens=150, output_tokens=30, total_tokens=180),
        ]
        summary = summarize_usage(events)
        self.assertEqual(summary["status"], "complete")
        self.assertEqual(summary["prompt_tokens"], 250)
        self.assertEqual(summary["output_tokens"], 50)
        self.assertEqual(summary["total_tokens"], 300)
        self.assertTrue(summary["usage_complete"])
        self.assertFalse(summary["billing_ready"])
        self.assertEqual(summary["events"][1]["model"], "fallback")

    def test_usage_summary_never_treats_missing_metadata_as_zero_or_complete(self):
        event = ProviderUsage(
            provider="qwen", model="test", prompt_tokens=100,
            output_tokens=None, total_tokens=100,
        )
        summary = summarize_usage([event], unknown_attempts=1)
        self.assertEqual(summary["status"], "partial")
        self.assertIsNone(summary["output_tokens"])
        self.assertFalse(summary["usage_complete"])
        self.assertFalse(summary["billing_ready"])
        self.assertEqual(summary["unknown_attempts"], 1)

    def test_usage_summary_distinguishes_unavailable_from_unknown(self):
        self.assertEqual(summarize_usage([])["status"], "unavailable")
        self.assertEqual(summarize_usage([], unknown_attempts=1)["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
