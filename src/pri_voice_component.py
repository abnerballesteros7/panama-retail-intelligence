"""Browser voice controls for the floating PRI assistant.

The component captures speech through the browser SpeechRecognition API and
plays text only after a user click. Browser speech recognition may rely on the
browser vendor's own processing service; PRI does not send raw audio to Gemini.
"""
from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components


_COMPONENT_DIR = Path(__file__).parent / "pri_voice_component"
_voice_component = components.declare_component(
    "pri_voice_controls",
    path=str(_COMPONENT_DIR),
)


def render_voice_controls(
    *,
    assistant_text: str = "",
    language: str = "es-PA",
    key: str = "pri_voice_controls",
) -> dict | None:
    """Render microphone and speech controls; return a bounded UI event."""
    event = _voice_component(
        assistant_text=assistant_text[:6000] if isinstance(assistant_text, str) else "",
        language=language if language in {"es-PA", "es-ES", "en-US"} else "es-PA",
        key=key,
        default=None,
    )
    if not isinstance(event, dict):
        return None
    action = event.get("action")
    if action == "transcript":
        transcript = event.get("transcript")
        if isinstance(transcript, str):
            transcript = transcript.strip()[:8000]
            if transcript:
                event_id = event.get("event_id")
                return {
                    "action": "transcript",
                    "transcript": transcript,
                    "event_id": event_id[:80] if isinstance(event_id, str) else None,
                }
    if action in {"speaking", "stopped", "unsupported", "error"}:
        return {"action": action}
    return None
