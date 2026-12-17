"""Create an initial administrator when no administrator account exists."""

import logging

from sqlmodel import Session

from domain.user import UserRole, normalize_email, validate_new_password

from services.core.config import settings

from repository.repositories.user import UserRepository
from infra.auth.password_hasher import password_hasher


logger = logging.getLogger(__name__)


class BootstrapAdmin:
    """Manage initial administrator creation."""

    @staticmethod
    def execute(session: Session) -> bool:
        """Return True if an administrator was created, or False if one already exists."""
        try:
            # Check whether an administrator already exists.
            existing_admin = UserRepository.get_first_by_role(session, UserRole.ADMIN)
            if existing_admin is not None:
                logger.info("Initial administrator already exists.")
                return False

            # Retrieve bootstrap credentials from Vault.
            email		= settings.BOOTSTRAP_ADMIN_EMAIL
            password	= settings.BOOTSTRAP_ADMIN_PASSWORD
            full_name	= settings.BOOTSTRAP_ADMIN_FULL_NAME

            # Validate the credentials and normalize the email.
            email = BootstrapAdmin._validate_credentials(email, password, full_name)

            # Check that the email does not belong to another user.
            existing_user = UserRepository.get_by_email(session, email)
            if existing_user is not None:
                raise RuntimeError("The bootstrap administrator email already belongs to a non-administrator account.")

            # Hash the password.
            hashed_password = password_hasher.generate_password_hash(password)

            # Create the administrator.
            UserRepository.create(
                session			= session,
                email			= email,
                hashed_password	= hashed_password,
                full_name		= full_name.strip(),
                role			= UserRole.ADMIN,
                is_active		= True,
            )

            # Commit the transaction.
            session.commit()

            logger.info("Initial administrator created successfully.")
            return True
        except Exception:
            session.rollback()
            logger.exception("Administrator bootstrap failed.")
            raise

    @staticmethod
    def _validate_credentials(email: str, password: str, full_name: str) -> str:
        """Validate bootstrap credentials and return the normalized email."""

        if not email or not password:
            raise RuntimeError("No administrator exists and bootstrap credentials are not configured in Vault.")

        email = normalize_email(email)

        try:
            validate_new_password(password)
        except ValueError as error:
            raise RuntimeError(f"The bootstrap administrator password is invalid: {error}") from None
        
        if not full_name or not full_name.strip():
            raise RuntimeError("The bootstrap administrator full name is invalid.")

        return email
    