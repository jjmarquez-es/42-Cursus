"""Request complete document extraction responses from LiteLLM or Ollama (S-02, O-01).

Soporte dual para proveedores de IA: LiteLLM y Ollama.
Consulta runtime_settings_storage.get_active_ai_target() en cada petición.
"""

from typing import Any

import httpx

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


class DocumentAIClient:
    """Handle HTTP transport and provider response validation for LiteLLM or Ollama."""

    REQUEST_TIMEOUT_SECONDS = 180.0

    @classmethod
    async def request_completion(cls, messages: list[dict[str, str]]) -> str:
        """Return the complete text response from the configured model (LiteLLM or Ollama)."""

        # Obtener configuración activa desde runtime settings
        provider, base_url, model, api_key = runtime_settings_storage.get_active_ai_target()
        
        url = f"{base_url.rstrip('/')}/v1/chat/completions"
        
        headers = { "Content-Type": "application/json", }
        if api_key:  # Solo enviamos Authorization si hay clave (no vacío)
            headers["Authorization"] = f"Bearer {api_key}"
        
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": 0.0,
            "stream": False,
            "reasoning_effort": "none",
        }

        async with httpx.AsyncClient(timeout=cls.REQUEST_TIMEOUT_SECONDS) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()

        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            # O-01: Limpieza defensiva de outputs para ambos proveedores
            raise ValueError("The AI provider returned an invalid response.") from None

        if not isinstance(content, str) or not content.strip():
            raise ValueError("The AI provider returned empty or invalid text content.")

        return content


document_ai_client = DocumentAIClient()
