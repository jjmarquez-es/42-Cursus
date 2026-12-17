"""Issue registration invitations and register users through verification codes."""

import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from domain.registration_invitation import RegistrationInvitation
from domain.user import User, UserRole, normalize_email

from services.core.config import settings
from services.notifications.notification import NotificationService
from services.users.contracts import InviteUserRequest, RegisterUserRequest, UserResponse

from repository.db_models import UserModel
from repository.repositories.registration_invitation import RegistrationInvitationRepository
from repository.repositories.user import UserRepository

from infra.auth.otp_service import otp_service
from infra.auth.password_hasher import password_hasher


logger = logging.getLogger(__name__)


class InvitationRegistration:
    """Manage invitation issuance and registration through verification codes."""

    @staticmethod
    def invite(session: Session, actor: User, data: InviteUserRequest) -> None:
        """Create or renew an invitation and send its code after committing."""

        InvitationRegistration._require_admin(actor)

        resend_seconds      = settings.INVITATION_RESEND_SECONDS
        expiration_minutes  = settings.INVITATION_EXPIRATION_MINUTES

        email = normalize_email(str(data.email))

        try:
            existing_user = UserRepository.get_by_email(session, email)
            if existing_user is not None:
                raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered.")

            # Retrieve the persisted invitation and lock its row if it exists.
            invitation_model = RegistrationInvitationRepository.get_by_email_for_update(session, email)

            now = datetime.now(timezone.utc)

            # Existing invitations remain locked until commit or rollback.
            if invitation_model is not None:
                # Convert the persistence model to the domain model.
                invitation = RegistrationInvitation.model_validate(invitation_model)
                if not invitation.can_resend(now, resend_seconds):
                    retry_after = invitation.retry_after_seconds(now, resend_seconds)
                    raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Wait before sending another invitation.",
                        headers={"Retry-After": str(retry_after)})

            # Generate a new code for invitation creation or renewal.
            invitation_id	= uuid4()
            invitation_code	= otp_service.generate_code()	# Generate the code and HMAC through OTPService.
            code_hash		= otp_service.generate_code_hash(invitation_id, invitation_code)
            expires_at		= now + timedelta(minutes=expiration_minutes)

            # Create the invitation.
            if invitation_model is None:
                RegistrationInvitationRepository.create(session, invitation_id, email, code_hash, expires_at, now)
            # Renew the invitation.
            else:
                RegistrationInvitationRepository.renew(session, invitation_model, invitation_id, code_hash, expires_at, now)

            session.commit()
        except IntegrityError as error:
            session.rollback()

            constraint_name = getattr(getattr(error.orig, "diag", None), "constraint_name", None)

            # FOR UPDATE does not lock nonexistent rows.
            # UNIQUE(email) resolves concurrent invitation creation.
            if constraint_name == "registration_invitations_email_key":
                raise HTTPException(status.HTTP_409_CONFLICT, "Another invitation was issued for this email. Retry later.") from None

            logger.exception(f"Could not issue registration invitation. actor_id={actor.user_id}")
            raise
        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception(f"Could not issue registration invitation. actor_id={actor.user_id}")
            raise

        # Delegate notification after committing the invitation.
        email_sent = NotificationService.notify_registration_invitation(email, invitation_code, expiration_minutes)
        if not email_sent:
            # The invitation remains stored. Resending generates another code after the minimum interval.
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                "The invitation was saved, but the email could not be sent. Retry after the resend interval.")

    @staticmethod
    def register(session: Session, data: RegisterUserRequest) -> UserResponse:
        """Verify the invitation code, create the user, and consume the invitation."""

        email			= normalize_email(str(data.email))
        invalid_code	= False
        response: UserResponse | None = None

        try:
            # Hold the invitation lock throughout the operation.
            invitation_model = RegistrationInvitationRepository.get_by_email_for_update(session, email)
            if invitation_model is None:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired invitation.")

            # Validate persisted data and build the domain model.
            invitation	= RegistrationInvitation.model_validate(invitation_model)
            now			= datetime.now(timezone.utc)

            # Expiration, consumption, and attempt limits are domain rules.
            if not invitation.can_register(now, settings.INVITATION_MAX_ATTEMPTS):
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired invitation.")

            # Cryptographic verification belongs to OTPService.
            valid_code = otp_service.verify_code_hash(invitation.invitation_id, data.invitation_code, invitation.code_hash)
            if not valid_code:
                RegistrationInvitationRepository.increment_attempts(session, invitation_model)

                # Persist the failed attempt before returning the HTTP error outside the transaction.
                session.commit()
                invalid_code = True
            else:
                # USER REGISTRATION
                user_model = InvitationRegistration._create_invited_user(session, email, data)

                RegistrationInvitationRepository.consume(session, invitation_model, consumed_at=datetime.now(timezone.utc))

                user		= User.model_validate(user_model)
                response	= UserResponse.model_validate(user)

                # Create the account and consume the invitation atomically.
                session.commit()
        except IntegrityError as error:
            session.rollback()
            constraint_name = getattr(getattr(error.orig, "diag", None), "constraint_name", None)

            # Handle concurrent account creation through another registration flow.
            if constraint_name == "users_email_key":
                raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered.") from None

            logger.exception("Could not register user through invitation.")
            raise
        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception("Could not register user through invitation.")
            raise

        if invalid_code:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired invitation.")
        if response is None:
            logger.error("Registration completed without a user response.")
            raise RuntimeError("Registration completed without a user response.")

        # Registration is already committed.
        # Notification failure must not turn successful registration into an error.
        try:
            NotificationService.notify_account_change(email, "Account created through invitation")
        except Exception:
            logger.exception("Could not send registration confirmation.")

        return response

    @staticmethod
    def _create_invited_user(session: Session, email: str, data: RegisterUserRequest) -> UserModel:
        """Create the invited user after checking for an existing account."""

        # The account may have been created after the invitation was issued.
        existing_user = UserRepository.get_by_email(session, email)
        if existing_user is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered.")

        hashed_password = password_hasher.generate_password_hash(data.password)

        user_model = UserRepository.create(session, email, hashed_password, data.full_name, UserRole.USER, is_active=True)
        return user_model

    @staticmethod
    def _require_admin(actor: User) -> None:
        """Require an active administrator."""
        if not actor.is_active or actor.role != UserRole.ADMIN:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an active administrator can invite users.")

    