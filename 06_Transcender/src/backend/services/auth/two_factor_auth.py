"""Manage verification challenges and two-factor authentication settings."""

import logging
from datetime import datetime, timedelta, timezone
from math import ceil
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlmodel import Session
# Run synchronous operations in a worker thread without blocking the event loop.
from starlette.concurrency import run_in_threadpool

from domain.user import User, ChallengePurpose

from services.core.config import settings
from services.notifications.notification import NotificationService

from repository.repositories.auth_challenge import AuthChallengeRepository
from repository.repositories.user import UserRepository

from infra.auth.otp_service import otp_service


logger = logging.getLogger(__name__)


class TwoFactorAuth:
    """Manage challenge creation, verification, and two-factor authentication changes."""

    OTP_EXPIRATION_MINUTES	= settings.OTP_EXPIRATION_MINUTES
    OTP_MAX_ATTEMPTS		= settings.OTP_MAX_ATTEMPTS

    # Transactional challenge issuance for login.
    @staticmethod
    def request_login_challenge(session: Session, user: User) -> UUID:
        """Create and send a login challenge, then commit its transaction."""
        try:
            challenge_id = TwoFactorAuth._create_and_send_challenge(session, user, ChallengePurpose.LOGIN)

            session.commit()
            return challenge_id
        except Exception:
            session.rollback()
            raise

    # Asynchronous login challenge issuance for Google authentication.
    @staticmethod
    async def request_login_challenge_async(session: Session, user: User) -> UUID:
        """Issue the login challenge in a worker thread."""
        return await run_in_threadpool(TwoFactorAuth.request_login_challenge, session, user)

    # REQUEST AND VERIFY TWO-FACTOR AUTHENTICATION CHANGES

    @staticmethod
    def request_two_factor_change(session: Session, user: User, purpose: ChallengePurpose) -> UUID:
        """Request a verification code to enable or disable two-factor authentication."""

        if purpose not in (ChallengePurpose.ENABLE_2FA, ChallengePurpose.DISABLE_2FA):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid two-factor authentication operation.")

        # ENABLE_2FA -> True / DISABLE_2FA -> False
        enabling = purpose == ChallengePurpose.ENABLE_2FA
        if user.two_factor_enabled == enabling:
            message = "Two-factor authentication is already enabled." if enabling else "Two-factor authentication is already disabled."
            raise HTTPException(status.HTTP_400_BAD_REQUEST, message)

        try:
            challenge_id = TwoFactorAuth._create_and_send_challenge(session, user, purpose)

            session.commit()
            return challenge_id
        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception(
                f"Could not request two-factor authentication change. user_id={user.user_id} purpose={purpose.value}"
            )
            raise

    @staticmethod
    def verify_two_factor_change(session: Session, user: User, challenge_id: UUID, code: str, purpose: ChallengePurpose) -> bool:
        """Verify the code and apply the requested two-factor authentication change."""

        if purpose not in (ChallengePurpose.ENABLE_2FA, ChallengePurpose.DISABLE_2FA):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid two-factor authentication operation.")

        # ENABLE_2FA -> True / DISABLE_2FA -> False
        enabling = purpose == ChallengePurpose.ENABLE_2FA
        if user.two_factor_enabled == enabling:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Two-factor authentication state has already changed")

        try:
            verified = TwoFactorAuth.verify_challenge(session, user, challenge_id, code, purpose)
            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception(
                f"Could not verify two-factor authentication change. user_id={user.user_id} purpose={purpose.value}"
            )
            raise

        if not verified:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired verification code.")

        action = "Two-factor authentication enabled" if enabling else "Two-factor authentication disabled"
        NotificationService.notify_account_change(user.email, action)
        return True

    # CHALLENGE CREATION

    @staticmethod
    def create_challenge(session: Session, user_id: UUID, purpose: ChallengePurpose) -> tuple[UUID, str]:
        """Enforce issuance limits and create a challenge with an internal verification code."""

        # Lock the account to serialize concurrent challenge requests.
        user_model = UserRepository.get_by_id_for_update(session, user_id)
        if user_model is None or not user_model.is_active:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "The credentials could not be validated.")

        # Check the time after acquiring the lock.
        now = datetime.now(timezone.utc)

        latest_challenge = AuthChallengeRepository.get_latest_by_user_and_purpose(session, user_id, purpose)
        if latest_challenge is not None:
            next_allowed_at = latest_challenge.created_at + timedelta(seconds=settings.OTP_RESEND_SECONDS)

            remaining_seconds = ceil((next_allowed_at - now).total_seconds())
            if remaining_seconds > 0:
                raise HTTPException(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    "Wait before requesting another verification code.",
                    headers={"Retry-After": str(remaining_seconds)},
                )

        # Generate the verification code and persist its hash.
        challenge_id	= uuid4()
        code			= otp_service.generate_code()
        code_hash		= otp_service.generate_code_hash(challenge_id, code)
        expires_at		= now + timedelta(minutes=TwoFactorAuth.OTP_EXPIRATION_MINUTES)

        AuthChallengeRepository.create(session, challenge_id, user_id, code_hash, expires_at, purpose)

        # The code is internal and must never be returned directly to the frontend.
        return (challenge_id, code)

    # CHALLENGE VERIFICATION

    @staticmethod
    def verify_challenge(
        session:		Session,
        user:			User,
        challenge_id:	UUID,
        code:			str,
        purpose:		ChallengePurpose,
    ) -> bool:
        """Verify and consume a challenge, updating attempts or 2FA status within the caller's transaction."""

        # Lock the challenge to prevent concurrent verification.
        challenge_model = AuthChallengeRepository.get_by_id_for_update(session, challenge_id)

        if challenge_model is None:
            return False
        if challenge_model.user_id != user.user_id:	# Check challenge ownership.
            return False
        if challenge_model.purpose != purpose:		# Check the challenge purpose.
            return False
        if challenge_model.consumed_at is not None:	# Check that the challenge has not been consumed.
            return False

        now = datetime.now(timezone.utc)
        if now >= challenge_model.expires_at:					# Check expiration.
            return False
        if challenge_model.attempts >= TwoFactorAuth.OTP_MAX_ATTEMPTS:	# Check the attempt limit.
            return False

        # Compare the verification code hashes securely.
        if not otp_service.verify_code_hash(challenge_id, code, challenge_model.code_hash):
            AuthChallengeRepository.increment_attempts(session, challenge_model)
            return False

        # Retrieve the persisted user when their two-factor status needs to change.
        user_model = None

        if purpose in (ChallengePurpose.ENABLE_2FA, ChallengePurpose.DISABLE_2FA):
            user_model = UserRepository.get_by_id(session, user.user_id)
            if user_model is None:
                return False

        # Login challenges leave user_model as None; only check status when a user was loaded.
        if user_model is not None:
            enabling = purpose == ChallengePurpose.ENABLE_2FA
            if user_model.two_factor_enabled == enabling:
                return False

        # Consume the challenge.
        AuthChallengeRepository.consume_challenge(session, challenge_model, now)

        # Update the two-factor authentication status through the repository.
        if purpose == ChallengePurpose.ENABLE_2FA:
            UserRepository.set_two_factor_status(session, user_model, True)
        elif purpose == ChallengePurpose.DISABLE_2FA:
            UserRepository.set_two_factor_status(session, user_model, False)
        return True

    @staticmethod
    def get_status(user: User) -> bool:
        """Return whether two-factor authentication is enabled for the user."""
        return user.two_factor_enabled

    @staticmethod
    def _create_and_send_challenge(session: Session, user: User, purpose: ChallengePurpose) -> UUID:
        """Create a challenge and send its verification code without committing."""

        (challenge_id, code) = TwoFactorAuth.create_challenge(session, user.user_id, purpose)

        # Send the verification code by email.
        expiration_minutes = TwoFactorAuth.OTP_EXPIRATION_MINUTES
        email_sent = NotificationService.notify_two_factor_code(user.email, code, expiration_minutes)
        if not email_sent:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Unable to send verification code.")

        return challenge_id
    