"""Google Gemini adapter for the provider-neutral PRI AI contract."""
from __future__ import annotations

import logging

from .base import (
    ProviderError, ProviderRequest, ProviderResponse, ProviderToolCall,
    normalize_usage_metadata,
)


def _status_code(exc):
    value = (
        getattr(exc, "code", None)
        or getattr(exc, "status_code", None)
        or getattr(exc, "status", None)
    )
    if hasattr(value, "value"):
        value = value.value
    return value


def _tool_declarations(tool_definitions, types):
    declarations = []
    for item in tool_definitions:
        function = item.get("function") if isinstance(item, dict) else None
        if not isinstance(function, dict):
            continue
        name = function.get("name")
        description = function.get("description")
        parameters = function.get("parameters")
        if not isinstance(name, str) or not isinstance(parameters, dict):
            continue
        schema = dict(parameters)
        schema.pop("additionalProperties", None)
        properties = schema.get("properties")
        if not properties and not schema.get("required"):
            declarations.append(types.FunctionDeclaration(
                name=name,
                description=str(description or ""),
            ))
        else:
            declarations.append(types.FunctionDeclaration(
                name=name,
                description=str(description or ""),
                parameters_json_schema=schema,
            ))
    return [types.Tool(function_declarations=declarations)] if declarations else []


class GeminiProvider:
    """Translate canonical requests to Gemini; never execute backend tools."""

    provider_name = "gemini"

    def __init__(self, api_key: str, model: str):
        self.api_key = str(api_key or "").strip()
        self.model = str(model or "").strip()
        if not self.api_key:
            raise ProviderError("Falta GEMINI_API_KEY en los Secrets de Streamlit.")
        if not self.model:
            raise ProviderError("El modelo de Gemini configurado no es válido.")
        self._client = None
        self._types = None

    def close(self):
        """Close the SDK client once, after all tool/model rounds are complete."""
        if self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
            finally:
                self._client = None

    def generate(self, request: ProviderRequest) -> ProviderResponse:
        try:
            if self._client is None:
                from google import genai
                from google.genai import types
                self._types = types
                self._client = genai.Client(
                    api_key=self.api_key,
                    http_options=types.HttpOptions(
                        timeout=12000,
                        retry_options=types.HttpRetryOptions(attempts=1),
                    ),
                )
            types = self._types

            contents = []
            pending_function_responses = []
            state = list(request.provider_state or [])
            state_index = 0

            for message in request.messages:
                role = message.get("role")
                # Flush prior tool results before the next model-generated turn.
                if pending_function_responses and role != "tool":
                    contents.append(types.Content(
                        role="user",
                        parts=pending_function_responses,
                    ))
                    pending_function_responses = []

                if role == "assistant" and message.get("tool_calls"):
                    if state_index >= len(state):
                        raise ProviderError(
                            "Gemini no conservó el contexto de una llamada de herramienta."
                        )
                    contents.append(state[state_index])
                    state_index += 1
                elif role == "tool":
                    name = message.get("name")
                    if not isinstance(name, str):
                        continue
                    pending_function_responses.append(
                        types.Part.from_function_response(
                            name=name,
                            response={"result": message.get("content")},
                        )
                    )
                elif role in {"user", "assistant"}:
                    text = message.get("content")
                    if isinstance(text, str) and text:
                        contents.append(types.Content(
                            role="model" if role == "assistant" else "user",
                            parts=[types.Part.from_text(text=text)],
                        ))

            if pending_function_responses:
                contents.append(types.Content(
                    role="user",
                    parts=pending_function_responses,
                ))

            response = self._client.models.generate_content(
                model=self.model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=request.system_instruction,
                    tools=_tool_declarations(request.tools, types) or None,
                    temperature=request.temperature,
                    max_output_tokens=request.max_output_tokens,
                ),
            )

            usage = normalize_usage_metadata(
                getattr(response, "usage_metadata", None),
                provider=self.provider_name,
                model=self.model,
            )
            raw_calls = list(response.function_calls or [])
            if not raw_calls:
                reply = response.text
                if isinstance(reply, str) and reply.strip():
                    return ProviderResponse(text=reply.strip(), usage=usage)
                raise ProviderError(
                    "Gemini no devolvió una respuesta de texto. Inténtalo nuevamente."
                )

            candidate_content = (
                response.candidates[0].content
                if response.candidates else None
            )
            if candidate_content is None:
                raise ProviderError(
                    "Gemini devolvió una llamada de herramienta incompleta."
                )

            calls = []
            for call in raw_calls:
                name = getattr(call, "name", None)
                if not isinstance(name, str) or not name:
                    continue
                calls.append(ProviderToolCall(
                    name=name,
                    arguments=getattr(call, "args", None),
                    call_id=getattr(call, "id", None),
                ))
            if not calls:
                raise ProviderError("Gemini solicitó una herramienta no válida.")

            return ProviderResponse(
                tool_calls=tuple(calls),
                provider_state=tuple(state + [candidate_content]),
                usage=usage,
            )
        except ProviderError:
            raise
        except Exception as exc:
            status_code = _status_code(exc)
            safe_detail = str(exc) or "Sin descripción proporcionada por el SDK."
            if self.api_key:
                safe_detail = safe_detail.replace(self.api_key, "[API_KEY_REDACTADA]")
            logging.getLogger(__name__).error(
                "PRI AI Gemini error | type=%s | status=%s | detail=%s",
                type(exc).__name__,
                status_code,
                safe_detail[:1200],
            )
            normalized = str(status_code or "").upper()
            if normalized in {"400", "INVALID_ARGUMENT"}:
                message = (
                    "Gemini rechazó el formato de la solicitud (400). "
                    "El detalle técnico quedó registrado en los logs de Streamlit."
                )
            elif normalized in {"401", "UNAUTHENTICATED"}:
                message = (
                    "Gemini rechazó la autenticación (401). Revisa GEMINI_API_KEY "
                    "en los Secrets de Streamlit."
                )
            elif normalized in {"403", "PERMISSION_DENIED"}:
                message = (
                    "Gemini denegó el acceso (403). Revisa permisos, disponibilidad "
                    "del modelo y restricciones de la API Key."
                )
            elif normalized in {"404", "NOT_FOUND"}:
                message = (
                    f"Gemini no encontró el modelo configurado ({self.model}). "
                    "Revisa GEMINI_MODEL en los Secrets de Streamlit."
                )
            elif normalized in {"429", "RESOURCE_EXHAUSTED"}:
                message = (
                    "Gemini alcanzó un límite de uso o cuota (429). "
                    "Revisa los límites de tu proyecto en Google AI Studio."
                )
            elif normalized in {"500", "502", "503", "504", "INTERNAL", "UNAVAILABLE"}:
                message = (
                    "El servicio de Gemini está presentando un problema temporal. "
                    "Inténtalo nuevamente más tarde."
                )
            else:
                message = (
                    "Gemini no pudo completar la solicitud. "
                    f"Error técnico: {type(exc).__name__}. "
                    "Consulta los logs de Streamlit para ver el detalle."
                )
            raise ProviderError(message, status_code) from exc
