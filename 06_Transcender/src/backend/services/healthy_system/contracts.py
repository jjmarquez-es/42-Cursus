"""Request contracts for system health and notification checks."""

from pydantic import BaseModel

from services.core.config import settings


# REQUEST CONTRACTS

class EmailTestRequest(BaseModel):
    """Recipient address for the email notification check."""
    email:	str = settings.FROM_EMAIL


class TelegramTestRequest(BaseModel):
    """Message sent during the Telegram notification check."""
    message:	str