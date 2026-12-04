# PRI Floating Assistant — browser voice slice (4 Dec 2026)

## Scope delivered in PR #203

- A Streamlit custom component hosts microphone and speech controls in a real browser iframe.
- Dictation uses the browser Web Speech API (SpeechRecognition / webkitSpeechRecognition) with es-PA as the requested language.
- A recognized final transcript is returned to Python as a bounded component event and inserted into the existing PRI prompt field.
- Response playback uses browser speechSynthesis, only after the user presses Leer respuesta.
- Detener cancels speech playback and aborts active recognition without submitting a partial transcript.
- Voice UI is rendered only when PRI AI passes its existing provider configuration and data-processing policy gates.
- No audio file, microphone stream, or audio payload is uploaded by PRI to Gemini. Speech recognition is delegated to the browser implementation.

## Browser and privacy limitations

- Speech recognition support varies by browser and operating system. Chromium browsers commonly expose the API; Safari, Firefox, embedded browsers, and managed devices may not.
- Browser speech recognition may use processing services operated by the browser vendor. The browser's own privacy policy and microphone permission controls apply. The user is shown this limitation in the component.
- If recognition is unavailable or microphone access is denied, users can continue with the existing text input.
- Speech synthesis availability and installed voices vary by device. Users can always read the text response.
- es-PA is requested; the browser may substitute an available Spanish voice or recognition locale.
- Playback is user-initiated. PRI does not automatically speak responses or record continuously.

## Security boundary

- The component is a UI adapter only. It cannot call database tools or change authorization.
- The transcript is trimmed and capped at 8,000 characters before entering the existing prompt flow.
- The backend continues to authenticate the principal, rebuild verified tenant context, enforce the provider data-processing gate, and validate each tool call through the PRI AI Security Engine and RLS.
- The active module hint remains allowlisted and informational; it does not grant permissions.
- Conversation history remains bounded and scoped to the authenticated user session.

## Validation still required

- Python unit tests cover transcript bounds, event filtering, language fallback, and event IDs.
- The main CI workflow runs Python, Docker, PostgreSQL, and pgTAP checks.
- A real browser microphone/TTS test across supported browsers is still required before calling voice production-ready. CI does not prove microphone permissions, browser speech service availability, device audio routing, or voice quality.
- No Supabase migration, production configuration change, new paid service, or merge is included in this slice.
