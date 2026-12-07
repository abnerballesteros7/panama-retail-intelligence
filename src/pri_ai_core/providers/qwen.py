"""Cloudflare Qwen adapter for the provider-neutral PRI AI contract.

Uses Cloudflare Workers AI's OpenAI-compatible Chat Completions endpoint. This adapter
translates messages and tool calls only; it never executes backend tools.
"""
from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from .base import (
    ProviderError,
    ProviderRequest,
    ProviderResponse,
    ProviderToolCall,
    ProviderUsage,
)


class QwenProvider:
    """Translate canonical PRI requests to Cloudflare Workers AI Qwen."""

    provider_name = "qwen"

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str,
    ):
        self.api_key = str(api_key or "").strip()
        self.model = str(model or "").strip()
        self.base_url = str(base_url or "").strip().rstrip("/")
        if not self.api_key:
            raise ProviderError("Falta QWEN_API_KEY (token de Cloudflare) en los Secrets de Streamlit.")
        if not self.model:
            raise ProviderError("El modelo Qwen configurado no es válido.")
        import re
        if not re.fullmatch(
            r"https://api\.cloudflare\.com/client/v4/accounts/[0-9a-fA-F]{32}/ai/v1",
            self.base_url,
        ):
            raise ProviderError(
                "QWEN_BASE_URL debe ser el endpoint de Cloudflare Workers AI "
                "con un Account ID de 32 caracteres hexadecimales."
            )
        self._client = httpx.Client(
            timeout=httpx.Timeout(120.0, connect=15.0),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )

    def close(self) -> None:
        """Close the HTTP client safely."""
        if self._client is not None:
            self._client.close()

    @staticmethod
    def _tool_definitions(definitions: tuple[dict[str, Any], ...]) -> list[dict]:
        tools = []
        for item in definitions:
            function = item.get("function") if isinstance(item, dict) else None
            if not isinstance(function, dict):
                continue
            name = function.get("name")
            parameters = function.get("parameters")
            if not isinstance(name, str) or not name or not isinstance(parameters, dict):
                continue
            tools.append({
                "type": "function",
                "function": {
                    "name": name,
                    "description": str(function.get("description") or ""),
                    "parameters": parameters,
                },
            })
        return tools

    @staticmethod
    def _messages(request: ProviderRequest) -> list[dict]:
        messages = [{"role": "system", "content": request.system_instruction}]
        for item in request.messages:
            role = item.get("role")
            if role in {"user", "assistant"}:
                message = {"role": role, "content": item.get("content") or ""}
                calls = item.get("tool_calls")
                if role == "assistant" and calls:
                    message["tool_calls"] = [
                        {
                            "id": str(call.get("id") or ""),
                            "type": "function",
                            "function": {
                                "name": str(call.get("name") or ""),
                                "arguments": json.dumps(
                                    call.get("arguments") or {},
                                    ensure_ascii=False,
                                    separators=(",", ":"),
                                ),
                            },
                        }
                        for call in calls
                    ]
                messages.append(message)
            elif role == "tool":
                call_id = item.get("call_id")
                if not isinstance(call_id, str) or not call_id:
                    raise ProviderError(
                        "Qwen recibió un resultado de herramienta sin identificador."
                    )
                content = item.get("content")
                messages.append({
                    "role": "tool",
                    "tool_call_id": call_id,
                    "content": json.dumps(
                        content,
                        ensure_ascii=False,
                        default=str,
                        separators=(",", ":"),
                    ),
                })
        return messages

    def generate(self, request: ProviderRequest) -> ProviderResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": self._messages(request),
            "temperature": request.temperature,
            "max_completion_tokens": request.max_output_tokens,
            # Keep inference cost predictable and tool execution serial.
            "reasoning_effort": "low",
            "parallel_tool_calls": False,
        }
        tools = self._tool_definitions(request.tools)
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        try:
            response = self._client.post(
                f"{self.base_url}/chat/completions",
                json=payload,
            )
            if response.status_code >= 400:
                detail = response.text[:1000]
                error_code = ""
                try:
                    error_payload = response.json()
                    error_info = error_payload.get("error", {}) if isinstance(error_payload, dict) else {}
                    if isinstance(error_info, dict):
                        error_code = str(error_info.get("code") or "")
                except (ValueError, TypeError):
                    pass
                if self.api_key:
                    detail = detail.replace(self.api_key, "[API_KEY_REDACTADA]")
                logging.getLogger(__name__).error(
                    "PRI AI Qwen error | status=%s | code=%s | detail=%s",
                    response.status_code,
                    error_code,
                    detail,
                )
                message = self._safe_http_error(response.status_code)
                raise ProviderError(message, response.status_code)

            data = response.json()
            choices = data.get("choices") if isinstance(data, dict) else None
            if not isinstance(choices, list) or not choices:
                raise ProviderError("Qwen no devolvió una respuesta utilizable.")
            if not isinstance(choices[0], dict):
                raise ProviderError("Qwen devolvió una opción con formato inesperado.")
            message = choices[0].get("message")
            if not isinstance(message, dict):
                raise ProviderError("Qwen devolvió un mensaje con formato inesperado.")
            usage_data = data.get("usage") or {}
            usage = None
            if isinstance(usage_data, dict):
                prompt_tokens = usage_data.get("prompt_tokens")
                output_tokens = usage_data.get("completion_tokens")
                total_tokens = usage_data.get("total_tokens")
                valid = lambda value: (
                    isinstance(value, int) and not isinstance(value, bool) and value >= 0
                )
                if any(valid(v) for v in (prompt_tokens, output_tokens, total_tokens)):
                    usage = ProviderUsage(
                        provider=self.provider_name,
                        model=self.model,
                        prompt_tokens=prompt_tokens if valid(prompt_tokens) else None,
                        output_tokens=output_tokens if valid(output_tokens) else None,
                        total_tokens=total_tokens if valid(total_tokens) else None,
                    )

            raw_calls = message.get("tool_calls") or []
            if raw_calls:
                calls = []
                for raw in raw_calls:
                    if not isinstance(raw, dict):
                        raise ProviderError("Qwen devolvió una llamada de herramienta no válida.")
                    call_id = raw.get("id")
                    if not isinstance(call_id, str) or not call_id.strip():
                        raise ProviderError(
                            "Qwen devolvió una llamada de herramienta sin identificador."
                        )
                    function = raw.get("function")
                    if not isinstance(function, dict):
                        raise ProviderError("Qwen devolvió una herramienta con formato no válido.")
                    name = function.get("name")
                    if not isinstance(name, str) or not name:
                        raise ProviderError("Qwen solicitó una herramienta no válida.")
                    raw_arguments = function.get("arguments") or "{}"
                    try:
                        arguments = (
                            json.loads(raw_arguments)
                            if isinstance(raw_arguments, str)
                            else raw_arguments
                        )
                    except (TypeError, ValueError) as exc:
                        raise ProviderError(
                            "Qwen devolvió argumentos de herramienta no válidos."
                        ) from exc
                    if not isinstance(arguments, dict):
                        raise ProviderError(
                            "Los argumentos de herramienta de Qwen deben ser un objeto."
                        )
                    calls.append(ProviderToolCall(
                        name=name,
                        arguments=arguments,
                        call_id=call_id,
                    ))
                return ProviderResponse(
                    text=message.get("content") or None,
                    tool_calls=tuple(calls),
                    usage=usage,
                )

            content = message.get("content")
            if not isinstance(content, str) or not content.strip():
                raise ProviderError("Qwen no devolvió una respuesta de texto.")
            return ProviderResponse(text=content.strip(), usage=usage)

        except ProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "Qwen tardó demasiado en responder. Inténtalo nuevamente."
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                "No fue posible conectar con Cloudflare Workers AI."
            ) from exc
        except (ValueError, TypeError, KeyError) as exc:
            raise ProviderError(
                "Qwen devolvió una respuesta con formato inesperado."
            ) from exc

    @staticmethod
    def _safe_http_error(status_code: int) -> str:
        if status_code == 400:
            return "Qwen rechazó el formato de la solicitud (400)."
        if status_code == 401:
            return "Cloudflare rechazó el token o el Account ID (401)."
        if status_code == 403:
            return "Cloudflare denegó el acceso al modelo (403)."
        if status_code == 404:
            return "No se encontró el endpoint o modelo Qwen configurado (404)."
        if status_code == 429:
            return "Qwen alcanzó un límite de uso o cuota (429)."
        if status_code >= 500:
            return "Cloudflare Workers AI presenta un problema temporal."
        return f"Qwen no pudo completar la solicitud (HTTP {status_code})."
