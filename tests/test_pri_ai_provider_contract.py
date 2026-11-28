"""Offline tests for the provider-neutral PRI AI contracts."""
import unittest
from dataclasses import FrozenInstanceError

from src.pri_ai_core.providers import (
    AIProvider,
    ProviderError,
    ProviderRequest,
    ProviderResponse,
    ProviderToolCall,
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


if __name__ == "__main__":
    unittest.main()
