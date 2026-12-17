"""Request complete and streaming chat responses from LiteLLM or Ollama (S-02, O-01, O-02).

Soporte dual para proveedores de IA: LiteLLM y Ollama.
Consulta runtime_settings_storage.get_active_ai_target() en cada petición.
"""

import json
import logging
import re
from typing import Any, AsyncGenerator, Optional

import httpx
from fastapi import HTTPException, status

# Importar runtime settings storage para soporte dual
try:
    from infra.settings.runtime_settings import runtime_settings_storage
except ImportError:
    # Fallback si no se puede importar
    class _FallbackSettings:
        active_provider = "litellm"
        litellm_base_url = "http://litellm:4000"
        litellm_model = "qwen-gpu"
        ollama_base_url = "http://ollama:11434"
        ollama_model = "llama3.1"
    
    runtime_settings_storage = _FallbackSettings()

logger = logging.getLogger(__name__)


class ChatAIClient:
    """Handle HTTP transport and provider response validation for LiteLLM or Ollama."""

    @staticmethod
    def _clean_json_output(content: str) -> str:
        """Strip <think> blocks and markdown code fences before JSON validation."""
        cleaned = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL | re.IGNORECASE).strip()
        fence_match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
        if fence_match:
            cleaned = fence_match.group(1).strip()
        return cleaned

    @staticmethod
    def _get_request_parameters(
        messages: list[dict[str, str]],
        *,
        stream: bool,
        json_mode: bool = False,
    ) -> dict[str, Any]:
        """Read current configuration from runtime settings for each request."""
        provider, base_url, model, api_key = runtime_settings_storage.get_active_ai_target()
        url = f"{base_url.rstrip('/')}/v1/chat/completions"

        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": 0.0,
            "stream": stream,
            "reasoning_effort": "none",
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        return {"url": url, "headers": headers, "json": payload}

    @classmethod
    async def request_completion(cls, messages: list[dict[str, str]], *, json_mode: bool = False) -> str:
        """Return a complete text response for catalog interpretation."""

        parameters = cls._get_request_parameters(messages, stream=False, json_mode=json_mode)

        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    parameters["url"],
                    headers=parameters["headers"],
                    json=parameters["json"],
                )
                response.raise_for_status()
        except httpx.HTTPError:
            logger.exception("Could not request a response from AI provider.")
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The AI engine is temporarily unavailable.") from None

        try:
            content = response.json()["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Empty or invalid response content.")
            if json_mode:
                content = cls._clean_json_output(content)
                if not content:
                    raise ValueError("Empty JSON response after sanitization.")
        except (ValueError, KeyError, IndexError, TypeError):
            logger.warning("AI provider returned an invalid text response. Model=%s", parameters["json"].get("model", "unknown"))
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, "The AI engine returned an invalid response.") from None

        return content

    @classmethod
    async def stream_completion(cls, messages: list[dict[str, str]]) -> AsyncGenerator[str, None]:
        """Yield text fragments for the user-facing answer."""

        parameters = cls._get_request_parameters(messages, stream=True)
        received_content = False

        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream("POST", parameters["url"], headers=parameters["headers"], json=parameters["json"]) as response:
                response.raise_for_status()

                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue

                    raw_event = line[5:].strip()
                    if not raw_event:
                        continue
                    if raw_event == "[DONE]":
                        break

                    event = json.loads(raw_event)
                    if not isinstance(event, dict) or "error" in event:
                        raise ValueError("Invalid AI streaming event.")

                    choices = event.get("choices")
                    if not choices:
                        continue

                    try:
                        token = choices[0]["delta"].get("content")
                    except (KeyError, IndexError, TypeError, AttributeError):
                        raise ValueError("Invalid AI streaming content.") from None

                    if token is not None and not isinstance(token, str):
                        raise ValueError("Invalid AI text fragment.")
                    if token:
                        received_content = True
                        yield token

        if not received_content:
            raise ValueError("AI provider returned an empty streaming response.")


chat_ai_client = ChatAIClient()
