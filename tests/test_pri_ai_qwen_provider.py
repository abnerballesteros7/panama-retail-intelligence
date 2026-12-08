"""Offline tests for the Qwen Cloudflare Workers AI adapter."""
import unittest
from unittest.mock import MagicMock, patch

from src.pri_ai_core.providers import ProviderError, ProviderRequest, QwenProvider


class QwenProviderTests(unittest.TestCase):
    def setUp(self):
        self.client = MagicMock()
        self.response = MagicMock()
        self.client.post.return_value = self.response
        self.client_factory = patch(
            "src.pri_ai_core.providers.qwen.httpx.Client",
            return_value=self.client,
        )
        self.client_factory.start()
        self.addCleanup(self.client_factory.stop)
        self.provider = QwenProvider(
            api_key="test-key",
            model="@cf/qwen/qwen3.8-27b",
            base_url="https://api.cloudflare.com/client/v4/accounts/00000000000000000000000000000000/ai/v1",
        )

    @staticmethod
    def request():
        return ProviderRequest(
            system_instruction="System instructions.",
            messages=({"role": "user", "content": "Resume ventas."},),
            tools=({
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
            },),
        )

    def test_translates_tool_call_and_usage(self):
        self.response.status_code = 200
        self.response.json.return_value = {
            "choices": [{
                "message": {
                    "content": None,
                    "tool_calls": [{
                        "id": "call-1",
                        "type": "function",
                        "function": {
                            "name": "get_sales_summary",
                            "arguments": '{"branch_id":11}',
                        },
                    }],
                },
            }],
            "usage": {
                "prompt_tokens": 100,
                "completion_tokens": 20,
                "total_tokens": 120,
            },
        }

        result = self.provider.generate(self.request())

        self.assertEqual(result.tool_calls[0].name, "get_sales_summary")
        self.assertEqual(result.tool_calls[0].arguments, {"branch_id": 11})
        self.assertEqual(result.tool_calls[0].call_id, "call-1")
        self.assertEqual(result.usage.provider, "qwen")
        self.assertEqual(result.usage.total_tokens, 120)
        payload = self.client.post.call_args.kwargs["json"]
        self.assertEqual(payload["model"], "@cf/qwen/qwen3.8-27b")
        self.assertEqual(payload["max_completion_tokens"], 850)
        self.assertEqual(payload["reasoning_effort"], "low")
        self.assertFalse(payload["parallel_tool_calls"])
        self.assertEqual(payload["messages"][0]["role"], "system")
        self.assertEqual(payload["tools"][0]["function"]["name"], "get_sales_summary")

    def test_serializes_tool_cycle_for_next_round(self):
        self.response.status_code = 200
        self.response.json.return_value = {
            "choices": [{"message": {"content": "Ventas resumidas.", "tool_calls": []}}],
            "usage": {},
        }
        request = ProviderRequest(
            system_instruction="System.",
            messages=(
                {"role": "user", "content": "Resume ventas."},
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
                    "content": {"sales": 42},
                },
            ),
        )

        result = self.provider.generate(request)

        self.assertEqual(result.text, "Ventas resumidas.")
        messages = self.client.post.call_args.kwargs["json"]["messages"]
        self.assertEqual(messages[2]["tool_calls"][0]["function"]["arguments"], '{"branch_id":11}')
        self.assertEqual(messages[3]["tool_call_id"], "call-1")
        self.assertEqual(messages[3]["content"], '{"sales":42}')

    def test_rejects_http_quota_error_without_leaking_key(self):
        self.response.status_code = 429
        self.response.text = "quota error test-key private-business-data"
        with self.assertLogs("src.pri_ai_core.providers.qwen", level="ERROR") as logs:
            with self.assertRaises(ProviderError) as raised:
                self.provider.generate(self.request())
        self.assertEqual(raised.exception.status_code, 429)
        self.assertIn("cuota (429)", str(raised.exception))
        logged = "\n".join(logs.output)
        self.assertNotIn("test-key", logged)
        self.assertNotIn("private-business-data", logged)
        self.assertNotIn("quota error", logged)

    def test_rejects_unsafe_upstream_error_code_in_logs(self):
        self.response.status_code = 500
        self.response.json.return_value = {
            "error": {"code": "server-error\nprivate-business-data"}
        }
        with self.assertLogs("src.pri_ai_core.providers.qwen", level="ERROR") as logs:
            with self.assertRaises(ProviderError):
                self.provider.generate(self.request())
        logged = "\n".join(logs.output)
        self.assertNotIn("private-business-data", logged)
        self.assertIn("code=", logged)

    def test_requires_key_and_workspace_endpoint(self):
        with self.assertRaises(ProviderError):
            QwenProvider(api_key="", model="@cf/qwen/qwen3.8-27b", base_url="https://workspace/compatible-mode/v1")
        with self.assertRaises(ProviderError):
            QwenProvider(api_key="key", model="@cf/qwen/qwen3.8-27b", base_url="https://dashscope-intl.aliyuncs.com")

    def test_rejects_tool_call_without_identifier(self):
        self.response.status_code = 200
        self.response.json.return_value = {
            "choices": [{
                "message": {
                    "tool_calls": [{
                        "type": "function",
                        "function": {
                            "name": "get_sales_summary",
                            "arguments": '{"branch_id":11}',
                        },
                    }],
                },
            }],
            "usage": {},
        }
        with self.assertRaises(ProviderError) as raised:
            self.provider.generate(self.request())
        self.assertIn("sin identificador", str(raised.exception))

    def test_rejects_non_object_tool_arguments(self):
        self.response.status_code = 200
        self.response.json.return_value = {
            "choices": [{
                "message": {
                    "tool_calls": [{
                        "id": "call-1",
                        "type": "function",
                        "function": {
                            "name": "get_sales_summary",
                            "arguments": '["unexpected"]',
                        },
                    }],
                },
            }],
            "usage": {},
        }
        with self.assertRaises(ProviderError) as raised:
            self.provider.generate(self.request())
        self.assertIn("deben ser un objeto", str(raised.exception))

    def test_close_closes_http_client(self):
        self.provider.close()
        self.client.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
