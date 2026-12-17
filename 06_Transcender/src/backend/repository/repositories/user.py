"""User persistence queries and updates using the caller's database session."""

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import String, cast, func, or_
from sqlmodel import Session, select

from domain.user import UserRole, normalize_email

from repository.db_models import UserModel


class UserRepository:
    """Read and persist users without committing the caller's transaction."""

    @staticmethod
    def get_by_id(session: Session, user_id: UUID) -> UserModel | None:
        """Find a user by ID."""
        return session.get(UserModel, user_id)

    @staticmethod
    def get_by_id_for_update(session: Session, user_id: UUID) -> UserModel | None:
        """Retrieve and lock a user until the caller commits or rolls back."""

        statement = (select(UserModel).where(UserModel.user_id == user_id)
            .with_for_update()
            # Refresh any user instance already loaded in the session.
            .execution_options(populate_existing=True)
        )
        user_model = session.exec(statement).first()
        return user_model

    @staticmethod
    def get_by_email(session: Session, email: str) -> UserModel | None:
        """Find a user by normalized email address."""

        normalized_email	= normalize_email(email)
        statement			= select(UserModel).where(UserModel.email == normalized_email)
        user_model			= session.exec(statement).first()
        return user_model

    @staticmethod
    def get_all(session: Session, skip: int = 0, limit: int = 100) -> list[UserModel]:
        """Retrieve users with pagination, ordered by creation date and ID."""

        # Return the most recently created users first.
        statement = (select(UserModel)
            .order_by(UserModel.created_at.desc(), UserModel.user_id).offset(skip).limit(limit))
        user_models = list(session.exec(statement).all())
        return user_models

    @staticmethod
    def get_active_admins_for_update(session: Session) -> list[UserModel]:
        """Retrieve and lock active administrators until commit or rollback."""

        statement = (select(UserModel).where(UserModel.role == UserRole.ADMIN, UserModel.is_active == True)
            .order_by(UserModel.user_id)
            .with_for_update()
            # Refresh any administrator instances already loaded in the session.
            .execution_options(populate_existing=True)
        )
        admin_models = list(session.exec(statement).all())
        return admin_models

    # Used to check whether an initial administrator already exists.
    @staticmethod
    def get_first_by_role(session: Session, role: UserRole) -> UserModel | None:
        """Return the first matching user without imposing an explicit order."""

        statement	= select(UserModel).where(UserModel.role == role)
        user_model	= session.exec(statement).first()
        return user_model

    @staticmethod
    def count_all(session: Session) -> int:
        """Return the total number of registered users."""

        statement	= select(func.count()).select_from(UserModel)
        count		= session.exec(statement).one()
        return count

    @staticmethod
    def count_active_admins(session: Session) -> int:
        """Return the number of active administrators."""

        statement	= select(UserModel).where(UserModel.role == UserRole.ADMIN, UserModel.is_active == True)
        count		= len(session.exec(statement).all())
        return count

    @staticmethod
    def create(
        session:			Session,
        email:				str,
        hashed_password:	str,
        full_name:			str,
        role:				UserRole = UserRole.USER,
        is_active:			bool = True,
    ) -> UserModel:
        """Create and flush a user whose password has already been hashed."""

        new_user = UserModel(
            email			= normalize_email(email),
            hashed_password	= hashed_password,
            full_name		= full_name,
            role			= role,
            is_active		= is_active,
        )
        session.add(new_user)
        session.flush()
        return new_user

    @staticmethod
    def update(session: Session, user: UserModel, update_data: dict[str, Any]) -> UserModel:
        """Update only full_name; email, role, status, and password have dedicated operations."""

        allowed_fields = {"full_name"}

        invalid_fields = set(update_data) - allowed_fields
        if invalid_fields:
            raise ValueError(f"Fields not allowed in update(): {', '.join(sorted(invalid_fields))}")

        profile_data	= update_data.copy()
        changed			= False

        for field, value in profile_data.items():
            if getattr(user, field) != value:
                setattr(user, field, value)
                changed = True

        # Update the timestamp and flush only when persisted values have changed.
        if changed:
            user.updated_at = datetime.now(timezone.utc)
            session.flush()

        return user

    @staticmethod
    def delete(session: Session, user: UserModel) -> None:
        """Delete a user and flush the change without committing."""
        session.delete(user)
        session.flush()

    @staticmethod
    def set_email(session: Session, user: UserModel, email: str) -> UserModel:
        """Set the normalized email and flush only when it changes."""

        normalized_email = normalize_email(email)
        if user.email != normalized_email:
            user.email		= normalized_email
            user.updated_at	= datetime.now(timezone.utc)

            session.flush()
        return user

    @staticmethod
    def set_role(session: Session, user: UserModel, role: UserRole) -> UserModel:
        """Set the user role and flush only when it changes."""

        if user.role != role:
            user.role		= role
            user.updated_at	= datetime.now(timezone.utc)

            session.flush()
        return user

    @staticmethod
    def set_active_status(session: Session, user: UserModel, is_active: bool) -> UserModel:
        """Set account activation status without deleting the user record."""

        if user.is_active != is_active:
            user.is_active	= is_active
            user.updated_at	= datetime.now(timezone.utc)

            session.flush()
        return user

    @staticmethod
    def set_password_hash(session: Session, user: UserModel, hashed_password: str) -> UserModel:
        """Set the password hash, update the timestamp, and flush the change."""

        user.hashed_password	= hashed_password
        user.updated_at			= datetime.now(timezone.utc)

        session.flush()
        return user

    # GOOGLE ACCOUNT LINKING

    @staticmethod
    def get_by_google_sub(session: Session, google_sub: str) -> UserModel | None:
        """Find a user by the linked Google account identifier."""
        statement = select(UserModel).where(UserModel.google_sub == google_sub)
        return session.exec(statement).first()

    @staticmethod
    def set_google_sub(session: Session, user: UserModel, google_sub: str | None) -> UserModel:
        """Link or unlink a Google account; None removes the existing link."""

        if user.google_sub != google_sub:
            user.google_sub	= google_sub
            user.updated_at	= datetime.now(timezone.utc)

            session.flush()
        return user

    # TWO-FACTOR AUTHENTICATION

    @staticmethod
    def set_two_factor_status(session: Session, user: UserModel, enabled: bool) -> UserModel:
        """Set two-factor authentication status and flush only when it changes."""

        if user.two_factor_enabled != enabled:
            user.two_factor_enabled	= enabled
            user.updated_at			= datetime.now(timezone.utc)

            session.flush()
        return user

    # ADVANCED SEARCH

    @staticmethod
    def search(
        session:		Session,
        skip:			int = 0,
        limit:			int = 100,
        search_term:	str | None = None,
        role:			UserRole | None = None,
        is_active:		bool | None = None,
        sort_by:		str = "created_at",
        sort_order:		str = "desc",
    ) -> tuple[list[UserModel], int]:
        """Search users and return the requested page with the total matching count."""

        statement = select(UserModel)

        # Search by name, email, or UUID; omit text filtering when the term is blank.
        term = (search_term or "").strip()
        if term:
            escaped_term	= term.replace("/", "//").replace("%", "/%").replace("_", "/_")
            pattern			= f"%{escaped_term}%"

            # Search across all three fields.
            statement = statement.where(
                or_(UserModel.full_name.ilike(pattern, escape="/"),
                    UserModel.email.ilike(pattern, escape="/"),
                    # Cast the UUID to text to support partial matches.
                    cast(UserModel.user_id, String).ilike(pattern, escape="/")))

        # Apply exact filters.
        if role is not None:
            statement = statement.where(UserModel.role == role)
        if is_active is not None:
            statement = statement.where(UserModel.is_active == is_active)

        # Count all matching users before applying pagination.
        count_statement	= select(func.count()).select_from(statement.subquery())
        total			= session.exec(count_statement).one()

        # Map the requested sort field to its database column.
        sort_columns = {
            "created_at":	UserModel.created_at,
            "full_name":	UserModel.full_name,
            "email":		UserModel.email,
            "role":			UserModel.role,
            "is_active":	UserModel.is_active,
        }
        column	= sort_columns[sort_by]
        order	= column.asc() if sort_order == "asc" else column.desc()

        # Apply pagination and retrieve users with a stable ID tie-breaker.
        statement = statement.order_by(order, UserModel.user_id).offset(skip).limit(limit)

        user_models = list(session.exec(statement).all())
        return (user_models, total)
