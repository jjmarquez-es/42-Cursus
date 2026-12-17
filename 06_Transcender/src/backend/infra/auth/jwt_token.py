"""Create and validate JWT access tokens."""

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

import jwt
from jwt import InvalidTokenError

from services.core.config import settings


# Capture the signing algorithm and token lifetime during module import.
JWT_ALGORITHM:					str = settings.JWT_ALGORITHM
ACCESS_TOKEN_EXPIRE_MINUTES:	int = settings.ACCESS_TOKEN_EXPIRE_MINUTES


class TokenService:
    """Generate access tokens and validate their claims and user identifiers."""

    def _get_secret_key(self) -> str:
        """Read and validate the current signing key for each operation."""

        secret_key = settings.JWT_SECRET_KEY
        if not secret_key or not secret_key.strip():
            raise RuntimeError("JWT_SECRET_KEY is not set. Check the secrets in Vault.")

        if len(secret_key.encode("utf-8")) < 32:
            raise RuntimeError("JWT_SECRET_KEY must be at least 32 bytes.")

        return secret_key

    def create_access_token(self, user_id: str) -> str:
        """Create an access token containing the user identifier and UTC timestamps."""

        if not user_id or not user_id.strip():
            raise ValueError("The user identifier is mandatory.")

        now = datetime.now(timezone.utc)
        payload = {
            "sub":	str(user_id),	# User identifier.
            "iat":	now,			# Issued at.
            "exp":	now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),	# Expires at.
        }
        access_token = jwt.encode(payload, self._get_secret_key(), algorithm=JWT_ALGORITHM)

        return access_token

    def decode_access_token(self, token: str) -> dict[str, Any]:
        """Validate the token and required claims, returning the decoded payload."""

        payload = jwt.decode(
            token,
            self._get_secret_key(),
            algorithms	= [JWT_ALGORITHM],
            options		= {"require": ["sub", "iat", "exp"]},
        )

        # Require a nonblank string as the user identifier.
        subject = payload.get("sub")
        if not isinstance(subject, str) or not subject.strip():
            raise InvalidTokenError("The token does not contain a valid identifier.")

        return payload

    def get_user_id_from_token(self, token: str) -> UUID:
        """Return the user UUID from a valid token or raise a normalized value error."""

        try:
            payload = self.decode_access_token(token)

            subject = payload.get("sub")
            if not isinstance(subject, str):
                raise InvalidTokenError("Invalid token subject.")

            return UUID(subject)
        except (InvalidTokenError, ValueError) as error:
            raise ValueError("Invalid access token.") from error


# Global instance.
jwt_token_service = TokenService()