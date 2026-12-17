"""Application service for dynamic AI provider (LiteLLM / Ollama) and admin Telegram settings (N-01, N-02).

Seguridad: **NUNCA** exponer TELEGRAM_BOT_TOKEN ni LITELLM_API_KEY en respuestas HTTP.
"""

import logging
from typing import Any

import httpx
from fastapi import HTTPException, status

from infra.notifications.telegram import telegram_service
from infra.security.vault import vault
from infra.settings.runtime_settings import runtime_settings_storage
from services.core.config import settings as app_settings
from services.settings.contracts import (
    AISettingsResponse,
    TestAISettingsRequest,
    UpdateAISettingsRequest,
)


logger = logging.getLogger(__name__)


class SettingsAIManagement:
    """Coordinate runtime AI provider configuration and connectivity checks."""

    @staticmethod
    def _is_telegram_configured() -> bool:
        return bool(telegram_service._get_bot_token() and telegram_service._get_chat_id())

    @staticmethod
    def _build_response(current: dict[str, Any]) -> AISettingsResponse:
        """Build response with non-secret fields only (never expose TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, or LITELLM_API_KEY)."""
        try:
            smtp_server = str(app_settings.SMTP_SERVER or "").strip()
        except Exception:
            smtp_server = ""

        try:
            smtp_port = int(app_settings.SMTP_PORT) if app_settings.SMTP_PORT is not None else None
        except Exception:
            smtp_port = None

        return AISettingsResponse(
            active_provider=current["active_provider"],
            litellm_base_url=current["litellm_base_url"],
            litellm_model=current["litellm_model"],
            ollama_base_url=current["ollama_base_url"],
            ollama_model=current["ollama_model"],
            telegram_admin_notifications_enabled=bool(current.get("telegram_admin_notifications_enabled", True)),
            telegram_configured=SettingsAIManagement._is_telegram_configured(),
            smtp_server=smtp_server,
            smtp_port=smtp_port,
        )

    @staticmethod
    def get_ai_settings() -> AISettingsResponse:
        """Return the current runtime AI and admin Telegram configuration."""
        return SettingsAIManagement._build_response(runtime_settings_storage.get_settings())

    @staticmethod
    def update_ai_settings(data: UpdateAISettingsRequest, actor_email: str | None = None) -> AISettingsResponse:
        """Persist updated AI and Telegram settings and notify admin Telegram when enabled."""
        try:
            updated = runtime_settings_storage.update_settings(
                active_provider=data.active_provider,
                litellm_base_url=data.litellm_base_url,
                litellm_model=data.litellm_model,
                ollama_base_url=data.ollama_base_url,
                ollama_model=data.ollama_model,
                telegram_admin_notifications_enabled=data.telegram_admin_notifications_enabled,
            )

            try:
                if updated.get("telegram_admin_notifications_enabled", True):
                    active_provider = updated["active_provider"]
                    active_model = updated[f"{active_provider}_model"]
                    actor_line = f"\n👤 Admin: `{actor_email}`" if actor_email else ""
                    telegram_service.send_notification_sync(
                        message=(
                            "⚙️ *Configuración IA Actualizada*\n\n"
                            f"🤖 Proveedor: `{active_provider}`\n"
                            f"📦 Modelo: `{active_model}`{actor_line}"
                        )
                    )
            except Exception:
                logger.warning("Could not send Telegram notification after AI settings update.")

            return SettingsAIManagement._build_response(updated)

        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except HTTPException:
            raise
        except Exception as exc:
            logger.exception("Unexpected error updating AI settings.")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not update AI configuration.",
            ) from exc

    @staticmethod
    async def test_ai_settings(data: TestAISettingsRequest | None = None) -> dict[str, Any]:
        """Test connectivity against Ollama (/api/tags) or LiteLLM (/v1/models)."""
        if data is None:
            provider, base_url, model, api_key = runtime_settings_storage.get_active_ai_target()
        else:
            provider = data.provider
            base_url = data.base_url.strip()
            model = data.model.strip()
            if provider == "litellm":
                try:
                    api_key = app_settings.LITELLM_API_KEY
                except Exception:
                    api_key = ""
            else:
                api_key = ""

        headers: dict[str, str] = {"Accept": "application/json"}
        if provider == "ollama":
            test_url = f"{base_url.rstrip('/')}/api/tags"
        else:
            test_url = f"{base_url.rstrip('/')}/v1/models"
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"

        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                response = await client.get(test_url, headers=headers)
        except httpx.TimeoutException as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Tiempo de espera agotado conectando con {provider.upper()} en {base_url}.",
            ) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"No se pudo conectar con {provider.upper()} en {base_url}: {type(exc).__name__}.",
            ) from exc

        if response.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"{provider.upper()} respondió HTTP {response.status_code}.",
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"{provider.upper()} devolvió una respuesta JSON no válida.",
            ) from exc

        if provider == "ollama":
            models = [m.get("name", "") for m in payload.get("models", []) if isinstance(m, dict)]
            matched = any(name == model or name.startswith(f"{model}:") for name in models)
            if matched:
                return {
                    "ok": True,
                    "provider": provider,
                    "detail": f"Ollama conectado correctamente. Modelo '{model}' disponible.",
                }
            sample = ", ".join(models[:5]) if models else "ninguno"
            return {
                "ok": True,
                "provider": provider,
                "detail": f"Ollama responde, pero el modelo '{model}' no aparece descargado. Disponibles: {sample}.",
            }

        models_count = len(payload.get("data", [])) if isinstance(payload.get("data"), list) else 0
        return {
            "ok": True,
            "provider": provider,
            "detail": f"LiteLLM conectado correctamente ({models_count} modelo(s) expuestos).",
        }

    @staticmethod
    def reload_notification_settings() -> AISettingsResponse:
        """
        Recargar configuraciones de notificaciones desde Vault y devolver configuración actualizada (N-02).
        
        Llama a vault.reload_notifications() y devuelve get_ai_settings().
        
        Returns:
            AISettingsResponse con campos adicionales telegram_chat_id, smtp_server, smtp_port cargados de Vault.
        """
        vault.reload_notifications()
        return SettingsAIManagement._build_response(runtime_settings_storage.get_settings())

