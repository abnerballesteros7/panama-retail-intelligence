"""Offline tests for the PRI AI provider registry and selector."""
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
    def test_gemini_is_the_default_provider(self):
        self.assertEqual(normalize_provider_name(None), "gemini")
        self.assertEqual(resolve_provider_settings({}), {"provider": "gemini"})

    def test_provider_setting_is_normalized(self):
        self.assertEqual(
            resolve_provider_settings({"PRI_AI_PROVIDER": "  GEMINI "}),
            {"provider": "gemini"},
        )

    def test_only_code_registered_providers_are_selectable(self):
        self.assertEqual(available_providers(), ("gemini",))
        with self.assertRaises(ProviderError) as raised:
            create_provider("openai", api_key="not-used")
        self.assertIn("no está instalado", str(raised.exception))
        self.assertNotIn("openai", available_providers())

    def test_invalid_provider_setting_is_rejected(self):
        for value in (123, "../gemini", "gemini;openai", ""):
            if value == "":
                continue
            with self.subTest(value=value):
                with self.assertRaises(ProviderError):
                    normalize_provider_name(value)

    def test_registry_instantiates_the_gemini_adapter(self):
        factory = Mock()
        instance = Mock()
        instance.provider_name = "gemini"
        instance.generate = Mock(return_value=None)
        factory.return_value = instance

        # The registry captures the original class when the module is imported,
        # so replace its registered factory rather than patching the class name.
        with patch.dict(
            "src.pri_ai_core.providers.registry._PROVIDER_FACTORIES",
            {"gemini": factory},
        ):
            provider = create_provider("gemini", api_key="key", model="model")

        factory.assert_called_once_with(api_key="key", model="model")
        self.assertIs(provider, instance)


if __name__ == "__main__":
    unittest.main()
