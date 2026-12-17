"""Operations performed by users on their own accounts."""

import logging

from fastapi import HTTPException, status
from sqlmodel import Session

from domain.user import User

from services.users.contracts import UpdateUserRequest, ChangeUserPasswordRequest, UserResponse
from services.notifications.notification import NotificationService

from repository.repositories.user import UserRepository
from infra.auth.password_hasher import password_hasher

logger = logging.getLogger(__name__)


class UserAccount:
    """Manage the authenticated user's profile and password."""

    @staticmethod
    def update_profile(session: Session, data: UpdateUserRequest, actor: User) -> UserResponse:
        """Update the active user's profile and notify them after commit."""
        try:
            UserAccount._require_active_user(actor)

            user_model = UserRepository.get_by_id(session, actor.user_id)
            if user_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")

            update_data = data.model_dump(exclude_unset=True)
            if not update_data:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "No fields provided for update.")

            # Avoid writes and notifications when the profile has not changed.
            has_changes = any(getattr(user_model, field) != value for field, value in update_data.items())
            if not has_changes:
                return UserResponse.model_validate(user_model)

            updated_user_model	= UserRepository.update(session, user_model, update_data)
            updated_user		= User.model_validate(updated_user_model)
            response			= UserResponse.model_validate(updated_user)

            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception(f"Could not update own profile. user_id={actor.user_id}")
            raise

        NotificationService.notify_account_change(updated_user.email, "Account profile updated")

        return response

    @staticmethod
    def change_password(session: Session, data: ChangeUserPasswordRequest, actor: User) -> UserResponse:
        """Change the active user's password and notify them after commit."""
        try:
            UserAccount._require_active_user(actor)

            # Lock the user before checking and changing the password.
            user_model = UserRepository.get_by_id_for_update(session, actor.user_id)
            if user_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")

            # Recheck the account status using the locked record.
            UserAccount._require_active_user(User.model_validate(user_model))

            password_is_valid = password_hasher.verify_password(data.current_password, user_model.hashed_password)
            if not password_is_valid:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect.")

            if password_hasher.verify_password(data.new_password, user_model.hashed_password):
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "The new password must be different from the current password.")

            new_password_hash = password_hasher.generate_password_hash(data.new_password)

            updated_user_model	= UserRepository.set_password_hash(session, user_model, new_password_hash)
            updated_user		= User.model_validate(updated_user_model)
            response			= UserResponse.model_validate(updated_user)

            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception(f"Could not change own password. user_id={actor.user_id}")
            raise

        NotificationService.notify_account_change(updated_user.email, "Account password changed")

        return response

    @staticmethod
    def _require_active_user(actor: User) -> None:
        """Reject account changes requested by an inactive user."""

        if not actor.is_active:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Inactive users cannot modify their account.")
        