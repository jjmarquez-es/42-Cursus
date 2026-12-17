"""Send notifications to the configured Telegram chat (N-01).

Soporte para parámetro force para test y validación de habilitación.
"""

import logging
from typing import Optional

import httpx

# Importar runtime settings storage para verificar habilitación
try:
    from infra.settings.runtime_settings import runtime_settings_storage
except ImportError:
    # Fallback si no se puede importar
    class _FallbackSettings:
        telegram_admin_notifications_enabled = True
    
    runtime_settings_storage = _FallbackSettings()

from services.core.config import settings


logger = logging.getLogger(__name__)


class TelegramService:
    """Send Telegram messages using an asynchronous HTTP client."""

    def __init__(self):
        self._client = httpx.Client(timeout=5.0)
    
    async def send_notification(self, message: str, force: bool = False) -> bool:
        """
        Enviar notificación asíncrona.
        
        Args:
            message: Mensaje a enviar
            force: Si True, envía incluso si telegram_admin_notifications_enabled=False (para test)
        
        Returns:
            True si se envió, False si no pudo enviarse
        
        Seguridad: Solo envía si force=True o si is_telegram_admin_enabled() es True.
        """
        
        # Verificar habilitación (salvo en force=True para test)
        if not force and not self.is_telegram_admin_enabled():
            logger.debug("Telegram admin notifications disabled (not force mode).")
            return False
        
        # Verificar credenciales
        bot_token = self._get_bot_token()
        chat_id = self._get_chat_id()
        
        if not bot_token or not chat_id:
            logger.debug("Telegram credentials not configured.")
            return False
        
        return await self._send_with_client(message)
    
    def send_notification_sync(self, message: str, force: bool = False) -> bool:
        """
        Enviar notificación síncrona.
        
        Args:
            message: Mensaje a enviar
            force: Si True, envía incluso si telegram_admin_notifications_enabled=False (para test)
        
        Returns:
            True si se envió, False si no pudo enviarse
        
        Seguridad: Solo envía si force=True o si is_telegram_admin_enabled() es True.
        """
        
        # Verificar habilitación (salvo en force=True para test)
        if not force and not self.is_telegram_admin_enabled():
            logger.debug("Telegram admin notifications disabled (not force mode).")
            return False
        
        # Verificar credenciales
        bot_token = self._get_bot_token()
        chat_id = self._get_chat_id()
        
        bot_token = (self._get_bot_token() or "").strip()
        chat_id = str(self._get_chat_id() or "").strip()

        if not bot_token or not chat_id:
            logger.warning("Telegram credentials not configured in Vault (missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID).")
            return False

        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        payload = {
            "chat_id": chat_id,
            "text": f"*Alerta de Seguridad*\n\n{message}",
            "parse_mode": "Markdown",
        }
        try:
            with httpx.Client(timeout=5.0) as client:
                response = client.post(url, json=payload)
                if response.status_code == 400:
                    # Retry without Markdown parse_mode when text contains unescaped '_' (e.g., IO_moon, filenames)
                    fallback_payload = {
                        "chat_id": chat_id,
                        "text": f"Alerta de Seguridad\n\n{message}",
                    }
                    response = client.post(url, json=fallback_payload)

                if response.status_code == 200:
                    logger.info("Telegram notification sent successfully (sync).")
                    return True

                detail = ""
                try:
                    detail = response.json().get("description", "")
                except Exception:
                    pass
                logger.error("Telegram API returned HTTP %s (sync): %s", response.status_code, detail)
                return False
        except Exception as e:
            logger.error("Could not send Telegram notification synchronously. error=%s", type(e).__name__)
            return False

    async def _send_with_client(self, message: str) -> bool:
        """Internal async send method with automatic plain-text fallback on Markdown HTTP 400."""
        bot_token = (self._get_bot_token() or "").strip()
        chat_id = str(self._get_chat_id() or "").strip()

        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        payload = {
            "chat_id": chat_id,
            "text": f"*Alerta de Seguridad*\n\n{message}",
            "parse_mode": "Markdown",
        }
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.post(url, json=payload)
                if response.status_code == 400:
                    # Retry without Markdown parse_mode when text contains unescaped '_' (e.g., IO_moon, filenames)
                    fallback_payload = {
                        "chat_id": chat_id,
                        "text": f"Alerta de Seguridad\n\n{message}",
                    }
                    response = await client.post(url, json=fallback_payload)

                if response.status_code == 200:
                    logger.info("Telegram notification sent successfully.")
                    return True

                detail = ""
                try:
                    detail = response.json().get("description", "")
                except Exception:
                    pass
                logger.error("Telegram API returned HTTP %s: %s", response.status_code, detail)
                return False
        except Exception as error:
            logger.error("Could not send Telegram notification. error_type=%s", type(error).__name__)
            return False
    
    def _get_bot_token(self) -> Optional[str]:
        """Get bot token from settings or runtime config."""
        if hasattr(settings, 'TELEGRAM_BOT_TOKEN'):
            return settings.TELEGRAM_BOT_TOKEN
        notifications = self.secrets.get("notifications", {})
        return notifications.get("bot_token")
    
    def _get_chat_id(self) -> Optional[str]:
        """Get chat ID from settings or runtime config."""
        if hasattr(settings, 'TELEGRAM_CHAT_ID'):
            return settings.TELEGRAM_CHAT_ID
        notifications = self.secrets.get("notifications", {})
        return notifications.get("chat_id")
    
    def is_telegram_admin_enabled(self) -> bool:
        """Check if Telegram admin notifications are enabled (N-01)."""
        return runtime_settings_storage.is_telegram_admin_enabled()
    
    # Mantener referencia a secrets para acceso directo si es necesario
    @property
    def secrets(self):
        """Acceso a VaultManager.secrets (no expone TELEGRAM_BOT_TOKEN en respuestas HTTP)."""
        try:
            from infra.security.vault import vault
            return vault.secrets.get("notifications", {})
        except Exception:
            return {}


# Global instance.
telegram_service = TelegramService()
