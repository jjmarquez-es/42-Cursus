"""Request and response contracts for authentication and two-factor verification."""

from uuid import UUID

from pydantic import BaseModel, Field

from services.core.config import settings


# RESPONSE CONTRACTS

class LoginResponse(BaseModel):
    """Authentication result containing a two-factor challenge or an access token."""

    requires_2fa:	bool = False
    challenge_id:	UUID | None = None
    access_token:	str | None = None
    token_type:		str | None = None


# REQUEST CONTRACTS

class VerifyTwoFactorCodeRequest(BaseModel):
    """Challenge identifier and verification code for a two-factor authentication operation."""

    challenge_id:	UUID
    code:			str = Field(
        min_length	= settings.OTP_LENGTH,
        max_length	= settings.OTP_LENGTH,
        pattern		= r"^[0-9]+$",
    )