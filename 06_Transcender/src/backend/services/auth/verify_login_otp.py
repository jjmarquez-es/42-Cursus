"""Verify the login code and complete two-factor authentication."""

import logging
from uuid import UUID

from fastapi import HTTPException, status
from sqlmodel import Session

from domain.user import User, ChallengePurpose

from services.auth.contracts import LoginResponse, VerifyTwoFactorCodeRequest
from services.auth.two_factor_auth import TwoFactorAuth

from repository.repositories.auth_challenge import AuthChallengeRepository
from repository.repositories.user import UserRepository

from infra.auth.jwt_token import jwt_token_service


logger = logging.getLogger(__name__)


class VerifyLoginOTP:
    """Verify login challenges and issue access tokens."""

    @staticmethod
    def execute(request: VerifyTwoFactorCodeRequest, session: Session) -> LoginResponse:
        """Verify the login code and return an access token after committing."""
        try:
            credentials_exception = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired verification code.")

            user = VerifyLoginOTP._get_login_user(session, request.challenge_id)

            try:
                # Verify and consume the challenge.
                verified = TwoFactorAuth.verify_challenge(
                    session			= session,
                    user			= user,
                    challenge_id	= request.challenge_id,
                    code			= request.code,
                    purpose			= ChallengePurpose.LOGIN,
                )

                # Generate the access token only after verifying the code.
                if verified:
                    access_token = jwt_token_service.create_access_token(str(user.user_id))

                # Commit failed attempts as well as successful verification.
                session.commit()
            except Exception:
                session.rollback()
                raise

            if not verified:
                raise credentials_exception
            response = LoginResponse(requires_2fa=False, access_token=access_token, token_type="bearer")
            return response        
        except HTTPException:
            raise
        except Exception:
            logger.exception(f"Could not verify login code. challenge_id={request.challenge_id}")
            raise

    @staticmethod
    def _get_login_user(session: Session, challenge_id: UUID) -> User:
        """Retrieve the active user with two-factor authentication enabled for the challenge."""

        credentials_exception = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired verification code.")

        # Retrieve the challenge.
        challenge_model = AuthChallengeRepository.get_by_id(session, challenge_id)
        if challenge_model is None:
            raise credentials_exception

        # Retrieve the user associated with the challenge.
        user_model = UserRepository.get_by_id(session, challenge_model.user_id)
        if user_model is None or not user_model.is_active or not user_model.two_factor_enabled:
            raise credentials_exception

        # Convert the persistence model to the domain model.
        user = User.model_validate(user_model)
        return user

