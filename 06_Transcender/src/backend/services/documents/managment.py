"""Access checks for individual documents."""
"""Delete documents and retain failed physical deletions for retry."""

import logging
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import text, delete
from sqlalchemy.exc import DBAPIError
from sqlmodel import Session, select

from domain.user import DOCUMENT_READ_ROLES, DOCUMENT_MANAGE_ROLES, User

from services.core.config import settings
from services.notifications.notification import NotificationService

from repository.db_models import DocumentModel, DocumentDeletionModel
from repository.repositories.document import DocumentRepository
from repository.repositories.user import UserRepository

logger = logging.getLogger(__name__)

class DocumentAccessControl:
    """Require global document access or ownership of the requested document."""

    @staticmethod
    def require_access(document: DocumentModel, actor: User) -> None:
        """Require global document access or ownership."""
        
        # These roles can access documents regardless of ownership.
        if actor.role in DOCUMENT_READ_ROLES:
            return
        # Other actors can access only documents they own.
        if document.owner_id != actor.user_id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to access this document.")


class DocumentDeleteService:
    """Delete document data and clean encrypted files safely."""
    
    MAX_CLEANUP_ATTEMPTS = settings.MAX_CLEANUP_ATTEMPTS

    @staticmethod
    def execute(session: Session, actor: User, file_id: UUID) -> bool:
        """Return True when cleanup finished, False when it is pending."""

        notification_email: str | None = None 
        
        try:
            # Also bound waits caused by CASCADE on linked records.
            session.exec(text("SET LOCAL lock_timeout = '1s'"))

            DocumentDeleteService._require_manager(actor)

            # Recheck permissions while preventing concurrent role changes.
            actor_model = UserRepository.get_by_id_for_update(session, actor.user_id)
            if actor_model is None:
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions to delete documents.")

            current_actor = User.model_validate(actor_model)
            DocumentDeleteService._require_manager(current_actor)

            document = DocumentRepository.get_by_id_for_update(session, file_id)
            if document is None:
                # A previous DELETE may have committed but left cleanup pending.
                pending = session.get(DocumentDeletionModel, file_id)
                if pending is None:
                    raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
            else:
                # Validate before committing any deletion.
                DocumentDeleteService._secure_path(document.storage_path)
                notification_email = str(current_actor.email)
                
                session.add(DocumentDeletionModel(
                    document_id        = file_id,
                    storage_path       = document.storage_path,
                    notification_email = notification_email ))
                # PostgreSQL applies the existing ON DELETE CASCADE.
                session.delete(document)

            # Metadata deletion and cleanup record commit together.
            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except DBAPIError as error:
            session.rollback()

            if getattr(error.orig, "pgcode", None) in (
                "55P03",  # Lock unavailable or lock timeout.
                "40P01"):  # Deadlock detected  
                raise HTTPException(status.HTTP_409_CONFLICT, "The document is busy. Retry later.") from None

            logger.exception(f"Database error deleting document. file_id={file_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "The document could not be deleted.") from None
        except Exception:
            session.rollback()
            logger.exception(f"Could not delete document. file_id={file_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "The document could not be deleted.") from None

        # NOTIFICATION -> notify only when this request deleted the original records.
        if notification_email is not None:
            NotificationService.notify_document_change(notification_email, "Document records deleted - physical cleanup requested", str(file_id))

        # Physical cleanup happens only after the transaction commits.
        physical_cleanup = DocumentDeleteService.cleanup_file(session, file_id)
        return physical_cleanup

    @staticmethod
    def cleanup_file(session: Session, file_id: UUID) -> bool:
        """Reserve an attempt, remove the file and clear its pending record."""

        # Reserve and persist an attempt before accessing the filesystem.
        try:
            statement = (select(DocumentDeletionModel).where(DocumentDeletionModel.document_id == file_id)
                .with_for_update(nowait=True)
                .execution_options(populate_existing=True))
            pending = session.exec(statement).first()

            if pending is None:
                session.rollback()
                return True
            if pending.attempts >= DocumentDeleteService.MAX_CLEANUP_ATTEMPTS:
                session.rollback()
                logger.warning(f"Cleanup limit reached; manual review required. file_id={file_id}")
                return False

            storage_path = pending.storage_path
            attempt = pending.attempts + 1

            pending.attempts = attempt
            session.add(pending)
            session.commit()

        except DBAPIError as error:
            session.rollback()
            if getattr(error.orig, "pgcode", None) == "55P03":
                # Another cleanup holds the row lock. No attempt is consumed.
                return False
            logger.exception(f"Could not reserve cleanup attempt. file_id={file_id}")
            return False

        except Exception:
            session.rollback()
            logger.exception(f"Could not reserve cleanup attempt. file_id={file_id}")
            return False

        # The attempt is already committed and survives failures or restarts.
        try:
            file_path = DocumentDeleteService._secure_path(storage_path)
            file_path.unlink(missing_ok=True)

        except Exception:
            logger.exception(f"Physical deletion failed. file_id={file_id} attempt={attempt}")
            if attempt >= DocumentDeleteService.MAX_CLEANUP_ATTEMPTS:
                logger.error(f"Cleanup exhausted all attempts; manual review required. file_id={file_id}")
            return False

        # Only the caller that removes the pending record sends the notification.
        try:
            session.exec(text("SET LOCAL lock_timeout = '1s'"))

            statement = (delete(DocumentDeletionModel).where(DocumentDeletionModel.document_id == file_id)
                .returning(DocumentDeletionModel.notification_email)
                .execution_options(synchronize_session=False))
            notification_row = session.exec(statement).first()
            session.commit()

        except Exception:
            session.rollback()
            logger.exception(f"File removed but pending record could not be cleared. file_id={file_id}")
            return False

        # NOTIFICATION -> Notify only when this caller removed the pending cleanup record.
        if notification_row is not None and notification_row[0]:
            NotificationService.notify_document_change(notification_row[0], "Document physical cleanup completed", str(file_id))

        return True

    @staticmethod
    def _secure_path(storage_path: str) -> Path:
        """Require a file located inside secure storage."""

        secure_directory = Path(settings.SECURE_DIR).resolve()
        file_path = Path(storage_path).resolve()
        if secure_directory not in file_path.parents:
            raise ValueError("Document path outside secure storage.")
        return file_path

    @staticmethod
    def _require_manager(actor: User) -> None:
        """Allow only active administrators and document managers."""
        
        if not actor.is_active or actor.role not in DOCUMENT_MANAGE_ROLES:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions to delete documents.")