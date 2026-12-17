"""Registration invitation persistence using the caller's database session."""

from datetime import datetime
from uuid import UUID

from sqlmodel import Session, select

from domain.user import normalize_email

from repository.db_models import RegistrationInvitationModel


class RegistrationInvitationRepository:
    """Read and persist registration invitations without committing transactions."""

    @staticmethod
    def get_by_email(session: Session, email: str) -> RegistrationInvitationModel | None:
        """Find an invitation by normalized email without locking the record."""

        normalized_email = normalize_email(email)
        statement = select(RegistrationInvitationModel).where(RegistrationInvitationModel.email == normalized_email)
        invitation_model = session.exec(statement).first()
        return invitation_model

    @staticmethod
    def get_by_email_for_update(session: Session, email: str) -> RegistrationInvitationModel | None:
        """Find an invitation by normalized email and lock it until commit or rollback."""

        normalized_email = normalize_email(email)
        statement = select(RegistrationInvitationModel).where(RegistrationInvitationModel.email == normalized_email).with_for_update()
        invitation_model = session.exec(statement).first()
        return invitation_model

    @staticmethod
    def create(
        session:		Session,
        invitation_id:	UUID,
        email:			str,
        code_hash:		str,
        expires_at:		datetime,
        issued_at:		datetime,
    ) -> RegistrationInvitationModel:
        """Create and flush a registration invitation without committing."""

        new_invitation = RegistrationInvitationModel(
            invitation_id	= invitation_id,
            email			= normalize_email(email),
            code_hash		= code_hash,
            expires_at		= expires_at,
            issued_at		= issued_at,
            attempts		= 0,
            consumed_at		= None,
        )
        session.add(new_invitation)
        session.flush()
        return new_invitation

    @staticmethod
    def renew(
        session:		Session,
        invitation:		RegistrationInvitationModel,
        invitation_id:	UUID,
        code_hash:		str,
        expires_at:		datetime,
        issued_at:		datetime,
    ) -> RegistrationInvitationModel:
        """Replace the invitation identifier and code, reset its state, and flush the changes."""

        invitation.invitation_id	= invitation_id
        invitation.code_hash		= code_hash
        invitation.expires_at		= expires_at
        invitation.issued_at		= issued_at
        invitation.attempts			= 0
        invitation.consumed_at		= None

        session.add(invitation)
        session.flush()
        return invitation

    @staticmethod
    def increment_attempts(session: Session, invitation: RegistrationInvitationModel) -> RegistrationInvitationModel:
        """Increment failed verification attempts and flush the change."""

        invitation.attempts += 1

        session.add(invitation)
        session.flush()
        return invitation

    @staticmethod
    def consume(session: Session, invitation: RegistrationInvitationModel, consumed_at: datetime) -> RegistrationInvitationModel:
        """Set the invitation consumption timestamp and flush the change."""

        invitation.consumed_at = consumed_at

        session.add(invitation)
        session.flush()
        return invitation

    @staticmethod
    def delete(session: Session, invitation: RegistrationInvitationModel) -> None:
        """Delete an invitation and flush without committing."""

        session.delete(invitation)
        session.flush()