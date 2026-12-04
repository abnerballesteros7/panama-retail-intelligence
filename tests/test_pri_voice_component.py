"""Tests for the browser-only PRI voice component boundary."""
import unittest
from unittest.mock import patch

from src import pri_voice_component


class PriVoiceComponentTests(unittest.TestCase):
    def test_transcript_event_is_bounded_and_preserves_event_id(self):
        with patch.object(
            pri_voice_component,
            "_voice_component",
            return_value={
                "action": "transcript",
                "transcript": "  consulta de ventas  ",
                "event_id": "1700000000-1",
            },
        ) as component:
            result = pri_voice_component.render_voice_controls(
                assistant_text="respuesta",
                language="es-PA",
            )

        self.assertEqual(
            result,
            {
                "action": "transcript",
                "transcript": "consulta de ventas",
                "event_id": "1700000000-1",
            },
        )
        self.assertEqual(component.call_args.kwargs["language"], "es-PA")
        self.assertEqual(component.call_args.kwargs["assistant_text"], "respuesta")

    def test_oversized_transcript_is_truncated(self):
        with patch.object(
            pri_voice_component,
            "_voice_component",
            return_value={"action": "transcript", "transcript": "x" * 9000},
        ):
            result = pri_voice_component.render_voice_controls()
        self.assertEqual(len(result["transcript"]), 8000)

    def test_unknown_language_falls_back_to_panama_spanish(self):
        with patch.object(
            pri_voice_component,
            "_voice_component",
            return_value=None,
        ) as component:
            pri_voice_component.render_voice_controls(language="unsafe")
        self.assertEqual(component.call_args.kwargs["language"], "es-PA")

    def test_unknown_component_actions_are_ignored(self):
        with patch.object(
            pri_voice_component,
            "_voice_component",
            return_value={"action": "execute_sql", "query": "select 1"},
        ):
            self.assertIsNone(pri_voice_component.render_voice_controls())


if __name__ == "__main__":
    unittest.main()
