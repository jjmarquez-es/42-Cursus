"""Atomic runtime settings storage for dynamic AI provider (LiteLLM / Ollama) and admin Telegram alerts."""

import json
import logging
import os
import threading
from pathlib import Path
from typing import Any

from services.core.config import settings as app_settings


logger = logging.getLogger(__name__)


class RuntimeSettingsStorage:
    """Persist runtime AI provider and admin notification preferences atomically."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._settings: dict[str, Any] | None = None

    def _file_path(self) -> Path:
        secure_dir = getattr(app_settings, "SECURE_DIR", "/storage/secure")
        return Path(secure_dir).parent / ".runtime_settings.json"

    @staticmethod
    def _safe_app_setting(attr: str, fallback: str) -> str:
        """Read a Vault-backed setting lazily without crashing if Vault is not loaded yet."""
        try:
            value = getattr(app_settings, attr)
            if isinstance(value, str) and value.strip():
                return value.strip()
        except Exception:
            pass
        return fallback

    def _default_settings(self) -> dict[str, Any]:
        return {
            "active_provider": self._safe_app_setting("AI_PROVIDER", "litellm"),
            "litellm_base_url": self._safe_app_setting("LITELLM_BASE_URL", "http://litellm:4000"),
            "litellm_model": self._safe_app_setting("LITELLM_MODEL", "qwen-gpu"),
            "ollama_base_url": os.getenv("OLLAMA_BASE_URL", "http://ollama:11434").strip() or "http://ollama:11434",
            "ollama_model": os.getenv("OLLAMA_MODEL", "llama3.1").strip() or "llama3.1",
            "telegram_admin_notifications_enabled": True,
        }

    def _load_unlocked(self) -> dict[str, Any]:
        defaults = self._default_settings()
        path = self._file_path()
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    merged = {**defaults, **data}
                    self._settings = merged
                    return merged
            except (OSError, ValueError, json.JSONDecodeError):
                logger.warning("Could not parse runtime settings at %s; using defaults.", path)
        self._settings = defaults
        return defaults

    def get_settings(self) -> dict[str, Any]:
        """Return the current runtime configuration."""
        with self._lock:
            if self._settings is None:
                self._load_unlocked()
            return dict(self._settings or self._default_settings())

    def update_settings(self, **kwargs: Any) -> dict[str, Any]:
        """Validate, update, and atomically persist runtime settings."""
        with self._lock:
            current = dict(self._settings) if self._settings is not None else self._load_unlocked()

            validators = {
                "active_provider": lambda v: v in ("litellm", "ollama"),
                "litellm_base_url": lambda v: isinstance(v, str) and v.startswith(("http://", "https://")),
                "litellm_model": lambda v: isinstance(v, str) and len(v.strip()) > 0,
                "ollama_base_url": lambda v: isinstance(v, str) and v.startswith(("http://", "https://")),
                "ollama_model": lambda v: isinstance(v, str) and len(v.strip()) > 0,
                "telegram_admin_notifications_enabled": lambda v: isinstance(v, bool),
            }

            for field, check in validators.items():
                if field in kwargs:
                    value = kwargs[field]
                    if isinstance(value, str):
                        value = value.strip()
                    if not check(value):
                        raise ValueError(f"Invalid value for {field}.")
                    current[field] = value

            path = self._file_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = path.with_suffix(".json.tmp")
            try:
                temp_path.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")
                os.replace(temp_path, path)
            except OSError:
                if temp_path.exists():
                    temp_path.unlink(missing_ok=True)
                raise

            self._settings = current
            return dict(current)

    def get_active_ai_target(self) -> tuple[str, str, str, str]:
        """Return (provider, base_url, model, api_key) for the currently active AI provider."""
        current = self.get_settings()
        provider = current["active_provider"]
        base_url = current[f"{provider}_base_url"]
        model = current[f"{provider}_model"]

        if provider == "litellm":
            api_key = self._safe_app_setting("LITELLM_API_KEY", os.getenv("LITELLM_API_KEY", ""))
        else:
            api_key = ""

        return provider, base_url, model, api_key

    def is_telegram_admin_enabled(self) -> bool:
        """Return whether administrative Telegram notifications are enabled."""
        return bool(self.get_settings().get("telegram_admin_notifications_enabled", True))


runtime_settings_storage = RuntimeSettingsStorage()
