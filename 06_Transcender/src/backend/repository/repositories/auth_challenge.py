"""Authentication challenge persistence using the caller's database session."""

from datetime import datetime
from uuid import UUID

from sqlmodel import Session, select

from domain.user import ChallengePurpose

from repository.db_models import AuthChallengeModel


class AuthChallengeRepository:
    """Read and persist authentication challenges without committing transactions."""

    @staticmethod
    def get_by_id(session: Session, challenge_id: UUID) -> AuthChallengeModel | None:
        """Find an authentication challenge by ID."""
        return session.get(AuthChallengeModel, challenge_id)

    @staticmethod
    def get_by_id_for_update(session: Session, challenge_id: UUID) -> AuthChallengeModel | None:
        """Retrieve and lock a challenge until the caller commits or rolls back."""

        statement = (select(AuthChallengeModel).where(AuthChallengeModel.challenge_id == challenge_id)
            .with_for_update()	# Hold the row lock for the duration of the transaction.
            .execution_options(populate_existing=True)
        )
        challenge_model = session.exec(statement).first()
        return challenge_model

    @staticmethod
    def get_latest_by_user_and_purpose(session:	Session, user_id: UUID, purpose: ChallengePurpose) -> AuthChallengeModel | None:
        """Retrieve the latest challenge issued for the user and purpose."""

        statement = (select(AuthChallengeModel).where(AuthChallengeModel.user_id == user_id, AuthChallengeModel.purpose == purpose)
            .order_by(AuthChallengeModel.created_at.desc(), AuthChallengeModel.challenge_id.desc())
            .limit(1)
        )
        challenge_model = session.exec(statement).first()
        return challenge_model

    @staticmethod
    def create(
        session:		Session,
        challenge_id:	UUID,
        user_id:		UUID,
        code_hash:		str,
        expires_at:		datetime,
        purpose:		ChallengePurpose,
    ) -> AuthChallengeModel:
        """Create and flush an authentication challenge without committing."""

        new_challenge = AuthChallengeModel(
            user_id			= user_id,
            challenge_id	= challenge_id,
            code_hash		= code_hash,
            expires_at		= expires_at,
            purpose			= purpose,
        )
        session.add(new_challenge)
        session.flush()
        return new_challenge

    @staticmethod
    def increment_attempts(session: Session, challenge: AuthChallengeModel) -> AuthChallengeModel:
        """Increment failed verification attempts and flush the change."""

        challenge.attempts += 1

        session.add(challenge)
        session.flush()
        return challenge

    @staticmethod
    def consume_challenge(session: Session, challenge: AuthChallengeModel, consumed_at: datetime) -> AuthChallengeModel:
        """Set the challenge consumption timestamp and flush the change."""

        challenge.consumed_at = consumed_at

        session.add(challenge)
        session.flush()
        return challenge
    