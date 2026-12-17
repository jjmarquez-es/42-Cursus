"""Read authorized original documents without persisting plaintext."""

import logging
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, status
from sqlmodel import Session

from domain.user import User

from services.core.config import settings
from services.documents.managment import DocumentAccessControl

from infra.security.encryption import encryption_service
from repository.repositories.document import DocumentRepository

logger = logging.getLogger(__name__)


class DocumentViewService:
    """Retrieve and decrypt an accessible original document."""

    @staticmethod
    def execute(session: Session, actor: User, file_id: UUID,) -> tuple[bytes, str, str]:
        """Return original bytes, MIME type and filename."""

        document = DocumentRepository.get_by_id(session, file_id)
        if document is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND,"Document not found.",)

        # Authorize before accessing storage or requesting the key.
        DocumentAccessControl.require_access(document, actor)

        if document.mime_type not in settings.ALLOWED_MIMES:
            raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Document format not supported.",)

        try:
            secure_directory = Path(settings.SECURE_DIR).resolve()
            file_path = Path(document.storage_path).resolve()

            if not file_path.is_relative_to(secure_directory):
                raise ValueError("Document path outside secure storage.")
            encrypted_bytes = file_path.read_bytes()
            
        except FileNotFoundError:
            raise HTTPException(status.HTTP_404_NOT_FOUND,"Document file not found.",) from None
        except Exception:
            logger.exception(f"Could not read document file. file_id={file_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "The document could not be retrieved.", ) from None

        try:
            content = encryption_service.decrypt_file_data(encrypted_bytes)
        except Exception:
            logger.exception(f"Could not decrypt document. file_id={file_id}")
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The document cannot be accessed at this time.") from None

        return (content, document.mime_type, document.filename)