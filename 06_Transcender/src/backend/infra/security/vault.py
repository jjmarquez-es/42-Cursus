"""Load mandatory Vault secrets into shared in-memory storage (N-01).

Seguridad: reload_notifications solo relee secret/IO_moon/notifications sin afectar otros secretos.
"""

import logging
import os
from typing import Any

import hvac


logger = logging.getLogger(__name__)


class VaultManager:
    """Maintain the Vault client and the currently loaded application secrets."""

    def __init__(self) -> None:
        """Create the client using the Vault address and token from the environment."""
        self.client = hvac.Client(url=os.getenv("VAULT_ADDR"), token=os.getenv("VAULT_TOKEN"))
        self.secrets: dict[str, Any] = {}

    def load_secrets(self) -> bool:
        """Load mandatory secrets in order and clear all cached values on failure."""

        # Replace previous values before attempting a new load.
        self.secrets = {}
        try:
            if not self.client.is_authenticated():
                logger.error("Vault is not authenticated.")
                return False

            paths = {
                "encryption": "IO_moon/encryption",
                "database": "IO_moon/database",
                "auth": "IO_moon/auth",
                "api_keys": "IO_moon/api_keys",
                "ai": "IO_moon/ai",
                "notifications": "IO_moon/notifications",
                "oauth": "IO_moon/oauth",
            }

            for name, path in paths.items():
                self.secrets[name] = self._read_required_secret(path)

            logger.info("All mandatory Vault secrets loaded successfully.")
            return True
        
        except Exception:
            self.secrets = {}
            logger.exception("Could not load mandatory Vault secrets.")
            return False

    def reload_notifications(self) -> bool:
        """
        Recargar únicamente secretos de notificaciones desde Vault.
        
        Seguridad: NO afecta otros secretos (encryption, database, etc.) si falla.
        
        Returns:
            True si se recargó con éxito, False si falló.
        """
        try:
            # Solo leer el path de notificaciones
            if not self.client.is_authenticated():
                logger.error("Vault is not authenticated.")
                return False
            
            response = self.client.secrets.kv.v2.read_secret_version(
                mount_point="secret", 
                path="IO_moon/notifications"
            )
            
            data = response.get("data", {}).get("data", {})
            
            if not isinstance(data, dict) or not data:
                logger.warning("Notifications secret is empty or invalid. Using cached values.")
                return False
            
            # Actualizar solo el diccionario de notificaciones
            self.secrets["notifications"] = data
            logger.info("Notifications secrets reloaded successfully from Vault.")
            return True
        
        except Exception as e:
            logger.exception(f"Could not reload notifications from Vault. Using cached values. error={type(e).__name__}")
            # No limpiamos otros secretos - los dejamos como estaban
            return False

    def _read_required_secret(self, path: str) -> dict[str, Any]:
        """Read a required KV v2 secret and require a nonempty dictionary."""

        response = self.client.secrets.kv.v2.read_secret_version(mount_point="secret", path=path)
        
        data = response["data"]["data"]
        if not isinstance(data, dict) or not data:
            raise ValueError(f"The mandatory secret '{path}' is empty or invalid.")
        
        return data


# Shared global instance.
vault = VaultManager()
