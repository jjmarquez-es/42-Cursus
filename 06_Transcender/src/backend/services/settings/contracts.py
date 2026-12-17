"""Contratos para endpoints /api/settings/ai (S-04, N-02).

Seguridad: **NUNCA** exponer TELEGRAM_BOT_TOKEN ni LITELLM_API_KEY en respuestas HTTP.
"""

from pydantic import BaseModel, Field


class AISettingsResponse(BaseModel):
    """Respuesta de GET /api/settings/ai y PUT /api/settings/ai (N-02).
    
    CAMPOS NO SECRETOS QUE PUEDEN EXPONERSE:
    - active_provider, litellm_base_url, litellm_model, ollama_base_url, ollama_model
    - telegram_admin_notifications_enabled, telegram_configured
    - telegram_chat_id (NUEVO): Solo el chat ID, NO el token del bot
    - smtp_server (NUEVO): URL o nombre del servidor SMTP
    - smtp_port (NUEVO): Puerto SMTP
    
    PROHIBIDO EXPONER:
    - TELEGRAM_BOT_TOKEN
    - LITELLM_API_KEY
    """
    
    active_provider: str = Field(..., description="Proveedor activo: 'litellm' o 'ollama'")
    litellm_base_url: str = Field(..., description="URL base de LiteLLM (ej: http://litellm:4000)")
    litellm_model: str = Field(..., description="Modelo de LiteLLM (ej: qwen-gpu)")
    ollama_base_url: str = Field(..., description="URL base de Ollama (ej: http://ollama:11434)")
    ollama_model: str = Field(..., description="Modelo de Ollama (ej: llama3.1)")
    telegram_admin_notifications_enabled: bool = Field(..., description="Notificaciones Telegram habilitadas")
    telegram_configured: bool = Field(..., description="Bot de Telegram configurado")
    
    # Campos no secretos adicionales (nunca exponer TELEGRAM_BOT_TOKEN ni TELEGRAM_CHAT_ID)
    smtp_server: str = Field(default="", description="Servidor SMTP")
    smtp_port: int | None = Field(default=None, description="Puerto SMTP")


class UpdateAISettingsRequest(BaseModel):
    """Solicitud para PUT /api/settings/ai."""
    
    active_provider: str = Field(..., pattern=r"^(litellm|ollama)$", description="Proveedor activo: 'litellm' o 'ollama'")
    litellm_base_url: str = Field(..., pattern=r"^https?://", description="URL base de LiteLLM (http/https)")
    litellm_model: str = Field(..., min_length=1, description="Modelo de LiteLLM")
    ollama_base_url: str = Field(..., pattern=r"^https?://", description="URL base de Ollama (http/https)")
    ollama_model: str = Field(..., min_length=1, description="Modelo de Ollama")
    telegram_admin_notifications_enabled: bool = Field(default=True, description="Habilitar notificaciones Telegram")


class TestAISettingsRequest(BaseModel):
    """Solicitud para POST /api/settings/ai/test."""
    
    provider: str = Field(..., pattern=r"^(litellm|ollama)$", description="Proveedor a probar")
    base_url: str = Field(..., pattern=r"^https?://", description="URL base del proveedor")
    model: str = Field(..., min_length=1, description="Modelo a probar")

