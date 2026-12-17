"""Administrative operations on user accounts (S-03).

Integración con notificaciones Telegram al administrador para eventos de usuario.
"""

import logging
from typing import Literal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from domain.user import User, UserRole

from services.users.contracts import CreateUserRequest, UpdateUserRequest, UpdateUserEmailRequest, UpdateUserRoleRequest, UpdateUserStatusRequest, ResetUserPasswordRequest, UserResponse, UserListResponse, UserSortField
from services.notifications.notification import NotificationService

from repository.repositories.user import UserRepository
from infra.auth.password_hasher import password_hasher


logger = logging.getLogger(__name__)


class AdminUserManagement:
    """Manage user accounts through administrative operations with Telegram notifications."""

    @staticmethod
    def create_user(session: Session, actor: User, data: CreateUserRequest) -> UserResponse:
        """Create a user account and notify them after commit."""
        try:
            AdminUserManagement._require_admin(actor)

            # Check whether the email is already registered.
            email = str(data.email)
            existing_user = UserRepository.get_by_email(session, email)
            if existing_user is not None:
                raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered.")

            # Hash the password before storing it.
            hashed_password = password_hasher.generate_password_hash(data.password)

            # Create the account with a controlled initial role and status.
            user_model = UserRepository.create(
                session = session,
                email = email,
                hashed_password = hashed_password,
                full_name = data.full_name,
                role = UserRole.USER,
                is_active = True,
            )

            user = User.model_validate(user_model)  # Convert the persistence model to the domain model.
            response = UserResponse.model_validate(user)  # Build the public response.
            session.commit()

        # Handle concurrent account creation with the same email.
        except IntegrityError as error:
            session.rollback()
            constraint_name = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
            if constraint_name == "users_email_key":
                raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered.") from None

            logger.exception(f"Could not create user. actor_id={actor.user_id}")
            raise
        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception(f"Could not create user. actor_id={actor.user_id}")
            raise

        # Notify the user after committing the account creation.
        NotificationService.notify_account_change(user.email, "Account created")

        return response

    @staticmethod
    def get_user(session: Session, actor: User, user_id: UUID) -> UserResponse:
        """Retrieve a user by ID after checking administrator permissions."""
        try:
            AdminUserManagement._require_admin(actor)

            user_model = UserRepository.get_by_id(session, user_id)
            if not user_model:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")

            user = User.model_validate(user_model)
            response = UserResponse.model_validate(user)
            return response
        except HTTPException:
            raise
        except Exception:
            logger.exception(f"Could not retrieve user. actor_id={actor.user_id} user_id={user_id}")
            raise

    @staticmethod
    def list_users(
        session: Session,
        actor: User,
        skip: int = 0,
        limit: int = 100,
        search_term: str | None = None,
        role: UserRole | None = None,
        is_active: bool | None = None,
        sort_by: UserSortField = "created_at",
        sort_order: Literal["asc", "desc"] = "desc",
    ) -> UserListResponse:
        """Search users with filtering, sorting, and pagination."""
        try:
            AdminUserManagement._require_admin(actor)

            # Query the repository.
            (user_models, total) = UserRepository.search(
                session = session,
                skip = skip,
                limit = limit,
                search_term = search_term,
                role = role,
                is_active = is_active,
                sort_by = sort_by,
                sort_order = sort_order,
            )

            # Convert the persistence models to domain models.
            users = [User.model_validate(user_model) for user_model in user_models]

            # Build the public response.
            items = [UserResponse.model_validate(user) for user in users]
            response = UserListResponse(items=items, total=total, skip=skip, limit=limit)
            return response
        except HTTPException:
            raise
        except Exception:
            logger.exception(f"Could not list users. actor_id={actor.user_id}")
            raise

    @staticmethod
    def update_profile(session: Session, actor: User, user_id: UUID, data: UpdateUserRequest) -> UserResponse:
        """Update a user's profile and notify them after commit."""
        try:
            AdminUserManagement._require_admin(actor)

            user_model = UserRepository.get_by_id(session, user_id)
            if user_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")

            # Include only the fields explicitly provided.
            update_data = data.model_dump(exclude_unset=True)
            if not update_data:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "No fields provided for update.")

            # Avoid writes and notifications when the profile has not changed.
            has_changes = any(getattr(user_model, field) != value for field, value in update_data.items())
            if not has_changes:
                return UserResponse.model_validate(user_model)

            updated_user_model = UserRepository.update(session, user_model, update_data)
            updated_user = User.model_validate(updated_user_model)
            response = UserResponse.model_validate(updated_user)

            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception(f"Could not update user profile. actor_id={actor.user_id} user_id={user_id}")
            raise

        # Notify the user after committing the profile update.
        NotificationService.notify_account_change(updated_user.email, "Profile updated by an administrator")

        return response

    @staticmethod
    def update_email(session: Session, actor: User, user_id: UUID, data: UpdateUserEmailRequest) -> UserResponse:
        """Change a user's email and notify both addresses after commit."""
        try:
            AdminUserManagement._require_admin(actor)

            user_model = UserRepository.get_by_id(session, user_id)
            if user_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")

            email = str(data.email)

            # Avoid writes and notifications when the email has not changed.
            previous_email = user_model.email
            if email == previous_email:
                return UserResponse.model_validate(user_model)

            # Check that the email does not belong to another account.
            existing_user = UserRepository.get_by_email(session, email)
            if existing_user is not None and existing_user.user_id != user_model.user_id:
                raise HTTPException(status.HTTP_409_CONFLICT, "A user with that email address already exists.")

            updated_user_model = UserRepository.set_email(session, user_model, email)
            updated_user = User.model_validate(updated_user_model)
            response = UserResponse.model_validate(updated_user)

            session.commit()

        # Handle concurrent changes to the same email.
        except IntegrityError as error:
            session.rollback()
            constraint_name = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
            if constraint_name == "users_email_key":
                raise HTTPException(status.HTTP_409_CONFLICT, "A user with that email address already exists.") from None

            logger.exception(f"Could not update user email. actor_id={actor.user_id} user_id={user_id}")
            raise
        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception(f"Could not update user email. actor_id={actor.user_id} user_id={user_id}")
            raise

        # Notify both email addresses.
        for recipient in (previous_email, updated_user.email):
            NotificationService.notify_account_change(recipient, "Account email modified by an administrator")

        return response

    @staticmethod
    def update_role(session: Session, actor: User, user_id: UUID, data: UpdateUserRoleRequest) -> UserResponse:
        """Change a user's role while preserving administrator safeguards."""
        try:
            actor = AdminUserManagement._require_admin_for_update(session, actor)

            user_model = UserRepository.get_by_id_for_update(session, user_id)
            if user_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")

            # Avoid writes and notifications when the role has not changed.
            if user_model.role == data.role:
                response = UserResponse.model_validate(user_model)
                session.commit()
                return response

            # ADMINISTRATOR SAFEGUARDS
            # Prevent administrators from removing their own administrator role.
            if actor.user_id == user_model.user_id and data.role != UserRole.ADMIN:
                AdminUserManagement._require_not_self(actor, User.model_validate(user_model))

            # Prevent removing the role from the last active administrator.
            if user_model.role == UserRole.ADMIN and user_model.is_active and data.role != UserRole.ADMIN:
                AdminUserManagement._require_another_active_admin(session)

            updated_user_model = UserRepository.set_role(session, user_model, data.role)
            updated_user = User.model_validate(updated_user_model)
            response = UserResponse.model_validate(updated_user)

            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception(f"Could not update user role. actor_id={actor.user_id} user_id={user_id}")
            raise

        # Notify the user about the account change.
        NotificationService.notify_account_change(updated_user.email, f"Account role changed to {updated_user.role.value}")

        return response

    # ACTIVATE / DEACTIVATE ACCOUNT
    @staticmethod
    def update_active_status(session: Session, actor: User, user_id: UUID, data: UpdateUserStatusRequest) -> UserResponse:
        """Activate or deactivate a user while preserving administrator safeguards."""
        try:
            actor = AdminUserManagement._require_admin_for_update(session, actor)

            user_model = UserRepository.get_by_id_for_update(session, user_id)
            if user_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")

            # Avoid writes and notifications when the status has not changed.
            if user_model.is_active == data.is_active:
                response = UserResponse.model_validate(user_model)
                session.commit()
                return response

            # ADMINISTRATOR SAFEGUARDS
            # Prevent administrators from deactivating their own account.
            if actor.user_id == user_model.user_id and not data.is_active:
                AdminUserManagement._require_not_self(actor, User.model_validate(user_model))

            # Prevent deactivating the last active administrator.
            if user_model.role == UserRole.ADMIN and user_model.is_active and not data.is_active:
                AdminUserManagement._require_another_active_admin(session)

            updated_user_model = UserRepository.set_active_status(session, user_model, data.is_active)
            updated_user = User.model_validate(updated_user_model)
            response = UserResponse.model_validate(updated_user)

            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception(f"Could not update user activation status. actor_id={actor.user_id} user_id={user_id}")
            raise

        # Notify the user about the administrative status change.
        action = ("Account activated by an administrator" if updated_user.is_active else "Account deactivated by an administrator")
        NotificationService.notify_account_change(updated_user.email, action)

        return response

    @staticmethod
    def reset_password(session: Session, actor: User, user_id: UUID, data: ResetUserPasswordRequest) -> UserResponse:
        """Reset a user's password and notify them after commit."""
        try:
            # Recheck administrator permissions while holding the locks.
            actor = AdminUserManagement._require_admin_for_update(session, actor)

            # Lock the target account before checking its password hash.
            user_model = UserRepository.get_by_id_for_update(session, user_id)
            if user_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")

            # Release locks even when the password has not changed.
            if password_hasher.verify_password(data.new_password, user_model.hashed_password):
                response = UserResponse.model_validate(user_model)
                session.commit()
                return response

            # Generate a hash only when the password needs to change.
            new_password_hash = password_hasher.generate_password_hash(data.new_password)
            updated_user_model = UserRepository.set_password_hash(session, user_model, new_password_hash)
            updated_user = User.model_validate(updated_user_model)
            response = UserResponse.model_validate(updated_user)

            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception(f"Could not reset user password. actor_id={actor.user_id} user_id={user_id}")
            raise

        NotificationService.notify_account_change(updated_user.email, "Account password reset by an administrator")

        return response

    @staticmethod
    def delete_user(session: Session, actor: User, user_id: UUID) -> None:
        """Delete a user while preserving administrator safeguards."""
        try:
            actor = AdminUserManagement._require_admin_for_update(session, actor)

            user_model = UserRepository.get_by_id_for_update(session, user_id)
            if not user_model:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")

            # ADMINISTRATOR SAFEGUARDS
            # Prevent administrators from deleting their own account.
            if actor.user_id == user_model.user_id:
                AdminUserManagement._require_not_self(actor, User.model_validate(user_model))

            # Prevent deleting the last active administrator.
            if user_model.role == UserRole.ADMIN and user_model.is_active:
                AdminUserManagement._require_another_active_admin(session)

            # Preserve the notification recipient before deleting the account.
            recipient_email = user_model.email

            UserRepository.delete(session, user_model)
            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception(f"Could not delete user. actor_id={actor.user_id} user_id={user_id}")
            raise

        NotificationService.notify_account_change(recipient_email, "Account deleted by an administrator")

    @staticmethod
    def _require_admin(actor: User) -> None:
        """Require an active administrator."""

        if not actor.is_active or actor.role != UserRole.ADMIN:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an active administrator can perform this operation.")

    @staticmethod
    def _require_admin_for_update(session: Session, actor: User) -> User:
        """Lock administrator accounts and recheck the actor's current permissions."""

        AdminUserManagement._require_admin(actor)

        # All protected operations acquire these locks first.
        UserRepository.get_active_admins_for_update(session)

        # Permissions may have changed while waiting for the locks.
        actor_model = UserRepository.get_by_id_for_update(session, actor.user_id)
        if actor_model is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an active administrator can perform this operation.")

        current_actor = User.model_validate(actor_model)
        AdminUserManagement._require_admin(current_actor)
        return current_actor

    @staticmethod
    def _require_another_active_admin(session: Session) -> None:
        """Prevent removing the last active administrator."""

        if UserRepository.count_active_admins(session) <= 1:
            raise HTTPException(status.HTTP_409_CONFLICT, "The operation cannot be completed because at least one active administrator must exist.")

    @staticmethod
    def _require_not_self(actor: User, target: User) -> None:
        """Reject protected operations on the administrator's own account."""

        if actor.user_id == target.user_id:
            raise HTTPException(status.HTTP_409_CONFLICT, "Administrators cannot perform this operation on their own account.")
