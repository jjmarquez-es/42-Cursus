"""Local user authentication."""

import logging

from fastapi import HTTPException, status
from sqlmodel import Session

from domain.user import User

from services.auth.contracts import LoginResponse
from services.auth.two_factor_auth import TwoFactorAuth

from repository.repositories.user import UserRepository

from infra.auth.password_hasher import password_hasher
from infra.auth.jwt_token import jwt_token_service


logger = logging.getLogger(__name__)


class AuthenticateUser:
    """Authenticate local users and initiate two-factor verification when required."""

    @staticmethod
    def execute(session: Session, email: str, password: str) -> LoginResponse:
        """Verify credentials and return a login challenge or an access token."""
        try:
            user = AuthenticateUser._authenticate_credentials(session, email, password)

            # TWO FACTOR AUTHENTICATION
            if user.two_factor_enabled:
                challenge_id = TwoFactorAuth.request_login_challenge(session, user)	
                response = LoginResponse(requires_2fa=True, challenge_id=challenge_id)
                return response

            # Generate an access token directly when two-factor authentication is disabled.
            access_token = jwt_token_service.create_access_token(str(user.user_id))

            response = LoginResponse(requires_2fa=False, access_token=access_token, token_type="bearer")
            return response
        except HTTPException:
            raise
        except Exception:
            logger.exception("Unexpected error during local authentication.")
            raise

    @staticmethod
    def _authenticate_credentials(session: Session, email: str, password: str)  -> User:
        """Verify local credentials and return the active domain user."""

        credentials_exception = HTTPException(
            status_code	= status.HTTP_401_UNAUTHORIZED,
            detail		= "Incorrect email or password.",
            headers		= {"WWW-Authenticate": "Bearer"},
        )

        # Retrieve the user.
        user_model = UserRepository.get_by_email(session, email)
        if user_model is None:
            raise credentials_exception

        # Verify the password.
        if not password_hasher.verify_password(password, user_model.hashed_password):
            raise credentials_exception

        # Convert to the domain model after verifying the credentials.
        user = User.model_validate(user_model)

        # Check that the account is active.
        if not user.is_active:
            raise credentials_exception

        return user