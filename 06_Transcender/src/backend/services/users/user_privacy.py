"""Export personal account data belonging to the authenticated user."""

from uuid import UUID
import logging
from datetime import datetime, timezone

from fastapi import HTTPException, status
from fastapi.responses import Response
from sqlmodel import Session
from sqlalchemy.exc import DBAPIError

from domain.user import User, UserRole, ChallengePurpose

from services.documents.contracts import DocumentResponse
from services.notifications.notification import NotificationService
from services.users.contracts import UserResponse, UserInvitationExportResponse, UserDataExportResponse, ConfirmAccountDeletionRequest
from services.auth.two_factor_auth import TwoFactorAuth

from repository.repositories.user import UserRepository
from repository.repositories.document import DocumentRepository
from repository.repositories.registration_invitation import RegistrationInvitationRepository

logger = logging.getLogger(__name__)


class UserPrivacy:
    """Manage personal data exports and confirmed account deletion."""

    @staticmethod
    def download_data(session: Session, actor: User) -> Response:
        """Build a downloadable JSON response containing the user's personal data."""

        export_data = UserPrivacy.export_data(session, actor)
        filename    = f"personal_data_{export_data.exported_at.strftime('%Y%m%d_%H%M%S')}.json"

        json_response = Response(
            content    = export_data.model_dump_json(indent=2),
            media_type = "application/json",
            headers    = {
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff"})
        return json_response

    @staticmethod
    def export_data(session: Session, actor: User) -> UserDataExportResponse:
        """Build a personal data export and notify the account owner."""

        try:
            UserPrivacy._require_active_user(actor)

            user_model = UserRepository.get_by_id(session, actor.user_id)
            if user_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")

            user = User.model_validate(user_model)
            UserPrivacy._require_active_user(user)

            # Always restrict document metadata to the authenticated account.
            document_rows 	= DocumentRepository.get_by_owner(session, user.user_id)
            documents 		= [ DocumentResponse.model_validate(dict(row._mapping)) for row in document_rows ]

            # Only the invitation matching the account's current email is included.
            invitation_model = RegistrationInvitationRepository.get_by_email(session, user.email)

            invitation = UserInvitationExportResponse.model_validate(invitation_model) if invitation_model is not None else None

            response = UserDataExportResponse(
                exported_at = datetime.now(timezone.utc),
                account     = UserResponse.model_validate(user),
                documents   = documents,
                invitation  = invitation)

        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception(f"Could not export personal data. user_id={actor.user_id}")
            raise

        NotificationService.notify_account_change(user.email, "Personal data export generated")
        return response

    ### ACCOUNT DELETION

    @staticmethod
    def request_account_deletion(session: Session, actor: User) -> UUID:
        """Create and email an account deletion challenge, then commit its transaction."""

        try:
            UserPrivacy._require_active_user(actor)

            # Lock the account before reading its current status and notification email.
            user_model = UserRepository.get_by_id_for_update(session, actor.user_id)
            if user_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")

            user = User.model_validate(user_model)
            UserPrivacy._require_active_user(user)

            (challenge_id, code) = TwoFactorAuth.create_challenge(session, user.user_id, ChallengePurpose.DELETE_ACCOUNT)

            email_sent = NotificationService.notify_account_deletion_code(user.email, code, TwoFactorAuth.OTP_EXPIRATION_MINUTES)
            if not email_sent:
                raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Unable to send account deletion verification code.")

            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception(f"Could not request account deletion. user_id={actor.user_id}")
            raise
        return challenge_id

    @staticmethod
    def confirm_account_deletion(session: Session, actor: User, data: ConfirmAccountDeletionRequest) -> None:
        """Verify the deletion code and remove the account and associated account data."""
        try:
            UserPrivacy._require_active_user(actor)

            # Follow the same lock order as administrative account management.
            UserRepository.get_active_admins_for_update(session)

            user_model = UserRepository.get_by_id_for_update(session, actor.user_id)
            if user_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")

            user = User.model_validate(user_model)
            UserPrivacy._require_active_user(user)

            # Check the persisted role while administrator changes remain locked.
            if user.role == UserRole.ADMIN and UserRepository.count_active_admins(session) <= 1:
                raise HTTPException(status.HTTP_409_CONFLICT, "The operation cannot be completed because at least one active administrator must exist.")

            verified = TwoFactorAuth.verify_challenge(session, user, data.challenge_id, data.code, ChallengePurpose.DELETE_ACCOUNT)
            if not verified:
                # Preserve failed verification attempts before returning the error.
                session.commit()
            else:
                # Preserve the recipient before deleting the account.
                recipient_email = user.email

                invitation_model = RegistrationInvitationRepository.get_by_email_for_update(session, recipient_email)
                if invitation_model is not None:
                    RegistrationInvitationRepository.delete(session, invitation_model)

                DocumentRepository.clear_deletion_notification_email(session, recipient_email)

                # PostgreSQL deletes authentication challenges and clears document ownership.
                UserRepository.delete(session, user_model)

                session.commit()
        except HTTPException:
            session.rollback()
            raise
        except DBAPIError as error:
            session.rollback()
            if getattr(error.orig, "pgcode", None) in ("55P03", "40P01", "23503"):
                raise HTTPException(status.HTTP_409_CONFLICT, "Related data is busy or has changed. Retry the operation.") from None
            logger.exception(f"Database error deleting own account. user_id={actor.user_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error") from error
        except Exception:
            session.rollback()
            logger.exception(f"Could not delete own account. user_id={actor.user_id}")
            raise

        if not verified:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired verification code.")

        UserPrivacy._notify_account_deleted(recipient_email)

    @staticmethod
    def _require_active_user(actor: User) -> None:
        """Require an active account for personal data operations."""
        if not actor.is_active:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Inactive users cannot perform personal data operations.")

    @staticmethod
    def _notify_account_deleted(to_email: str) -> None:
        """Notify committed account deletion without changing its result."""
        try:
            notified = NotificationService.notify_account_deleted(to_email)
            if not notified:
                logger.warning("Account deletion confirmation was not sent.")
        except Exception:
            logger.exception("Could not send account deletion confirmation.")