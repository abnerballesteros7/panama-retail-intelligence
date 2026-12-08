"""Offline tests for the Qwen-only PRI AI provider registry."""
import unittest
from unittest.mock import Mock, patch

from src.pri_ai_core.providers import ProviderError
from src.pri_ai_core.providers.registry import (
    available_providers,
    create_provider,
    normalize_provider_name,
    resolve_provider_settings,
)


class ProviderRegistryTests(unittest.TestCase):
    def test_qwen_is_the_default_and_only_provider(self):
        self.assertEqual(normalize_provider_name(None), "qwen")
        self.assertEqual(resolve_provider_settings({}), {"provider": "qwen"})
        self.assertEqual(available_providers(), ("qwen",))

    def test_provider_setting_is_normalized(self):
        self.assertEqual(
            resolve_provider_settings({"PRI_AI_PROVIDER": "  QWEN "}),
            {"provider": "qwen"},
        )

    def test_other_providers_are_rejected(self):
        for name in ("gemini", "openai", "unknown"):
            with self.subTest(name=name):
                with self.assertRaises(ProviderError):
                    resolve_provider_settings({"PRI_AI_PROVIDER": name})

    def test_invalid_provider_setting_is_rejected(self):
        for value in (123, "../qwen", "qwen;openai"):
            with self.subTest(value=value):
                with self.assertRaises(ProviderError):
                    normalize_provider_name(value)

    def test_registry_instantiates_the_qwen_adapter(self):
        factory = Mock()
        instance = Mock()
        instance.provider_name = "qwen"
        instance.generate = Mock(return_value=None)
        factory.return_value = instance
        with patch.dict(
            "src.pri_ai_core.providers.registry._PROVIDER_FACTORIES",
            {"qwen": factory},
        ):
            provider = create_provider(
                "qwen",
                api_key="key",
                model="@cf/qwen/qwen3.8-27b",
                base_url="https://api.cloudflare.com/client/v4/accounts/00000000000000000000000000000000/ai/v1",
            )
        factory.assert_called_once()
        self.assertIs(provider, instance)


if __name__ == "__main__":
    unittest.main()
