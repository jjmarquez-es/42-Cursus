"""Secure document upload with validation, quarantine, encryption, and cleanup."""

import hashlib
import logging
import os
import uuid
from pathlib import Path

from fastapi import UploadFile, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from domain.enums import ProcessStatus
from domain.user import User

from services.core.config import settings
from services.documents.contracts import ValidatedDocument
from services.documents.upload.file_validation import validate_file_type
from services.notifications.notification import NotificationService

from repository.repositories.document import DocumentRepository

from infra.security.antivirus import antivirus, ScanStatus
from infra.security.encryption import encryption_service


logger = logging.getLogger(__name__)


class DocumentUploadService:
    """Validate, encrypt, and register uploaded documents."""

    @staticmethod
    async def execute(session:	Session, actor:	User, file:	UploadFile) -> dict[str, str | None]:
        """Store an accepted document and notify after committing its metadata."""

        temp_path: 		str | None = None
        secure_path: 	str | None = None	

        # Track whether the database record has been committed.
        upload_committed = False

        try:
            validated_document	= DocumentUploadService._validate_document(file)
            temp_path			= validated_document.temp_path
            unique_filename		= validated_document.unique_filename
            file_mime			= validated_document.file_mime

            # Read only files that have passed validation.
            with open(temp_path, "rb") as document_file:
                document_bytes = document_file.read()

            # Calculate the hash of the original content.
            file_hash = hashlib.sha256(document_bytes).hexdigest()

            # Check for duplicates before encrypting and writing.
            existing_document = DocumentRepository.get_by_hash(session, file_hash)
            if existing_document is not None:
                # The temporary file is removed in finally.
                if existing_document.owner_id != actor.user_id:
                    raise HTTPException(status.HTTP_409_CONFLICT, "This document has already been registered.")

                response = {
                    "status":				"success",
                    "message":				"Este archivo ya se encontraba registrado.",
                    "file_id":				str(existing_document.document_id),
                    "original_filename":	existing_document.filename,
                    "path":					existing_document.storage_path,
                }
                return response

            # Encrypt and write the file to secure storage.
            encrypted_bytes = encryption_service.encrypt_file_data(document_bytes)
            secure_path		= os.path.join(settings.SECURE_DIR, unique_filename)

            with open(secure_path, "wb") as secure_file:
                secure_file.write(encrypted_bytes)

            # Remove the unencrypted temporary file as soon as it is no longer needed.
            os.remove(temp_path)
            temp_path = None

            # Register the document metadata in PostgreSQL.
            new_document = DocumentRepository.create(
                session			= session,
                filename		= file.filename,
                storage_path	= secure_path,
                mime_type		= file_mime,
                size_bytes		= len(document_bytes),
                hash_sha256		= file_hash,
                owner_id		= actor.user_id,
                status			= ProcessStatus.PENDING )
            
            # Prepare the response before committing.
            document_id = str(new_document.document_id)
            response = {
                "status":				"success",
                "file_id":				document_id,
                "original_filename":	file.filename,
                "path":					secure_path,
            }
            session.commit()

            # Preserve the encrypted file after its database record is committed.
            upload_committed = True

        except HTTPException:
            session.rollback()
            raise
        
        # Handle duplicates detected by the unique constraint.
        except IntegrityError as error:
            session.rollback()
            constraint_name = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
            if constraint_name == "documents_hash_sha256_key":
                raise HTTPException(status.HTTP_409_CONFLICT, "This document has already been registered. Retry the upload to retrieve it if it belongs to you.") from None

            logger.exception(f"Database constraint error during document upload. actor_id={actor.user_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal error while processing the document") from error

        except Exception:
            session.rollback()
            logger.exception(f"Unexpected error during document upload. actor_id={actor.user_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal error while processing the document") from None

        # Clean up after failures and early returns as well.
        finally:
            DocumentUploadService._remove_upload_file(temp_path)
            # Preserve encrypted files only when their database records were committed.
            if not upload_committed:
                DocumentUploadService._remove_upload_file(secure_path)

        # Notify after the upload has been committed.
        try:
            await NotificationService.notify_document_change_async(actor.email, "Document uploaded", reference=document_id)
        except Exception:
            logger.exception( f"The document change notification could not be sent. document_id={document_id}" )

        try:
            await NotificationService.notify_document_upload_telegram(file.filename, document_id)
        except Exception:
            logger.exception(f"The Telegram notification could not be sent. document_id={document_id}")

        return response

    @staticmethod
    def _validate_document(file: UploadFile) -> ValidatedDocument:
        """Copy and validate an upload, quarantining files identified as infected."""

        # Validate the MIME type declared by the client.
        if file.content_type not in settings.ALLOWED_MIMES:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Format not allowed")

        # Reject oversized files early when FastAPI or Starlette provides their size.
        if file.size is not None and file.size > settings.MAX_FILE_SIZE:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File too large")

        # Generate a unique identifier for the physical file.
        file_id 			= str(uuid.uuid4())
        (_, file_extension) = os.path.splitext(file.filename or "")
        unique_filename		= f"{file_id}{file_extension}"
        temp_path			= os.path.join(settings.TEMP_DIR, unique_filename)

        max_size	= settings.MAX_FILE_SIZE
        chunk_size	= 1024 * 1024  # 1 MiB
        total_size	= 0

        try:
            # Copy in chunks while enforcing the actual size limit.
            with open(temp_path, "wb") as temporary_file:
                while True:
                    chunk = file.file.read(chunk_size)
                    if not chunk:
                        break
                    total_size += len(chunk)
                    if total_size > max_size:
                        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File too large")

                    temporary_file.write(chunk)

            # Validate the actual content type against the original extension.
            file_mime = validate_file_type(temp_path, file.filename or "")

            # Scan the temporary file with ClamAV.
            scan_result = antivirus.scan_stream(temp_path)

            if scan_result.status == ScanStatus.INFECTED:
                DocumentUploadService._quarantine_document(temp_path, unique_filename, file_id)
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The file has been quarantined for security reasons.")

            if scan_result.status != ScanStatus.CLEAN:
                raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The file cannot be validated at this time. Check is clamav service down")

            # Return only files that have passed all validation steps.
            return ValidatedDocument(
                temp_path		= temp_path,
                file_id			= file_id,
                unique_filename	= unique_filename,
                file_mime		= file_mime,
                size_bytes		= total_size,
            )

        except Exception:
            # Remove files still in temporary storage.
            # Files moved to quarantine no longer exist at temp_path.
            try:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
            except OSError:
                logger.exception(f"The temporary file could not be deleted. file_id={file_id}")
            raise

    @staticmethod
    def _quarantine_document(temp_path: str, unique_filename: str, file_id: str) -> None:
        """Isolate an infected file with restricted directory and file permissions."""

        quarantine_dir = Path(settings.QUARANTINE_DIR)
        quarantine_dir.mkdir(parents=True, exist_ok=True)

        # Restrict access to the quarantine directory.
        quarantine_dir.chmod(0o700)
        quarantine_path = quarantine_dir / unique_filename

        try:
            # Move the infected file out of temporary storage.
            os.replace(temp_path, quarantine_path)
            # Allow access only to the owner.
            quarantine_path.chmod(0o600)

        except OSError:
            logger.exception(f"The infected file could not be quarantined. file_id={file_id}")
            # Delete the temporary file if it could not be moved to quarantine.
            try:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
            except OSError:
                logger.exception(f"The infected temporary file could not be deleted. file_id={file_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "A threat was detected, but its isolation could not be completed.")

    @staticmethod
    def _remove_upload_file(file_path: str | None) -> None:
        """Remove an upload file if it exists, logging unexpected cleanup failures."""
        if file_path is None:
            return
        try:
            os.remove(file_path)
        except FileNotFoundError:
            pass
        except OSError:
            logger.exception(f"The upload file could not be deleted. path={file_path}")
