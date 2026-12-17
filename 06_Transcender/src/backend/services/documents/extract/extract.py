"""Coordinate document decryption, text extraction, AI processing, and notifications."""

import json
import logging
import os
import uuid
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import DBAPIError
from sqlmodel import Session

from domain.enums import ProcessStatus
from domain.user import User

from services.core.config import settings
from services.documents.managment import DocumentAccessControl
from services.documents.upload.file_validation import validate_file_type
from services.notifications.notification import NotificationService
from services.documents.extract.prompts import EXTRACTION_SYSTEM_PROMPT

from repository.db_models import DocumentModel
from repository.repositories.document import DocumentRepository

from infra.documents.document_extractors import extract_text_from_pdf, extract_text_from_image
from infra.security.encryption import encryption_service
from infra.ai.document_ai_client import document_ai_client


logger = logging.getLogger(__name__)


class DocumentExtractService:
    """Extract structured document data and notify after committing the result."""

    @staticmethod
    async def execute(session:	Session, actor:	User, file_id: UUID) -> dict[str, Any]:
        """Extract data from an accessible document while preserving its processing lock."""

        # Initialize the path before processing so cleanup can run after failures.
        temporary_decrypted_path: str | None = None

        # Distinguish validation failures from failures during extraction.
        extraction_started = False

        try:
            # Retrieve and lock the document.
            target_document = DocumentRepository.get_by_id_for_update(session, file_id)
            if not target_document:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found in the system.")

            # Check access permissions for the document.
            DocumentAccessControl.require_access(target_document, actor)

            # Prevent extraction of completed documents or documents being processed.
            if target_document.status not in (ProcessStatus.PENDING, ProcessStatus.ERROR, ProcessStatus.EXTRACTED):
                raise HTTPException(status.HTTP_409_CONFLICT, "The document cannot be extracted in its current state.")

            if not os.path.exists(target_document.storage_path):
                raise HTTPException(status.HTTP_404_NOT_FOUND, "The encrypted physical file does not exist in secure storage.")

            (_, original_extension) = os.path.splitext(target_document.filename)

            # Update the status without committing the transaction.
            DocumentRepository.update_status(session, target_document, ProcessStatus.IN_PROGRESS)
            extraction_started = True

            # Decrypt the document into temporary storage.
            temporary_decrypted_path = DocumentExtractService._decrypt_and_stage_file( target_document.storage_path, original_extension )

            # Reject extension/content mismatches before text extraction.
            validate_file_type(temporary_decrypted_path, target_document.filename)

            # Extract text using the appropriate file format handler.
            extracted_document_text = DocumentExtractService._route_text_extraction( temporary_decrypted_path, original_extension.lower() )
            if not extracted_document_text.strip():
                raise ValueError("Could not extract any legible text from the document.")

            # Build the extraction instructions and provide the document as data.
            extraction_messages = DocumentExtractService._build_extraction_messages(extracted_document_text)

            # Request the complete response before interpreting its JSON.
            response_text = await document_ai_client.request_completion(extraction_messages)

            structured_extracted_data = DocumentExtractService._parse_extraction_response(response_text)

            # Prepare the successful result before committing.
            DocumentRepository.update_status(session, target_document, ProcessStatus.EXTRACTED)
            response = {
                "status":	"success",
                "file_id":	str(file_id),
                "data":		structured_extracted_data,
            }
            
            session.commit()
        # Preserve permission and validation responses.
        except HTTPException:
            session.rollback()
            raise
        # Handle database errors separately.
        except DBAPIError as error:
            session.rollback()

            # Report a conflict when another transaction holds the document lock.
            if getattr(error.orig, "pgcode", None) == "55P03":
                raise HTTPException(status.HTTP_409_CONFLICT, "The document is being processed. Retry later.") from None

            logger.exception(f"Database error during extraction. document_id={file_id} actor_id={actor.user_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Critical error during AI extraction process.") from error

        except Exception as error:
            logger.exception(f"Unexpected error during extraction. document_id={file_id} actor_id={actor.user_id}")

            # Persist ERROR without first releasing the document lock.
            if extraction_started:
                error_saved = DocumentExtractService._mark_extraction_error(session, target_document)
                if error_saved:
                    await NotificationService.notify_document_change_async(actor.email, "Document extraction failed", str(file_id))
            else:
                session.rollback()
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Critical error during AI extraction process.") from error

        finally:
            # Remove the decrypted temporary file after processing.
            if temporary_decrypted_path:
                try:
                    if os.path.exists(temporary_decrypted_path):
                        os.remove(temporary_decrypted_path)
                except OSError:
                    logger.exception(f"The decrypted temporary file could not be deleted. document_id={file_id}")

        # Notify after the extraction result has been committed.
        await NotificationService.notify_document_change_async(actor.email, "Document extraction completed", str(file_id))

        # Preserve the Telegram notification after commit.
        try:
            await NotificationService.notify_document_extraction_telegram(structured_extracted_data)
        except Exception:
            logger.exception(f"The Telegram notification could not be sent. document_id={file_id}")

        return response


    @staticmethod
    def _build_extraction_messages(document_text: str) -> list[dict[str, str]]:
        """Separate extraction instructions from the document text."""

        return [{   "role": "system",
                    "content": EXTRACTION_SYSTEM_PROMPT },
                {   "role": "user",
                    "content": document_text }]

    @staticmethod
    def _parse_extraction_response(response_text: str) -> dict[str, Any]:
        """Parse a JSON object and reject non-finite numbers."""

        extracted_data = json.loads(response_text)
        if not isinstance(extracted_data, dict):
            raise ValueError("The AI response must contain a JSON object.")

        # Raise ValueError if any value is NaN, Infinity or -Infinity.
        json.dumps(extracted_data, allow_nan=False)
        return extracted_data

    @staticmethod
    def _decrypt_and_stage_file(encrypted_storage_path:	str, original_extension: str) -> str:
        """Decrypt a stored document and return the path of its temporary copy."""

        temporary_decrypted_path = os.path.join(settings.TEMP_DIR, f"decrypted_{uuid.uuid4()}{original_extension}")

        with open(encrypted_storage_path, "rb") as encrypted_file:
            encrypted_bytes = encrypted_file.read()

        decrypted_bytes = encryption_service.decrypt_file_data(encrypted_bytes)

        try:
            with open(temporary_decrypted_path, "wb") as decrypted_file:
                decrypted_file.write(decrypted_bytes)
        except Exception:
            # Remove any partial file without masking the original write error.
            try:
                os.remove(temporary_decrypted_path)
            except FileNotFoundError:
                pass
            except OSError:
                logger.exception("Could not delete the partial decrypted temporary file.")
            raise

        return temporary_decrypted_path

    @staticmethod
    def _route_text_extraction(file_path: str, file_extension: str) -> str:
        """Select the text extractor associated with the document extension."""

        if file_extension == ".pdf":
            return extract_text_from_pdf(file_path)

        elif file_extension in (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp"):
            return extract_text_from_image(file_path)

        elif file_extension in (".txt", ".rtf"):
            with open(file_path, "r", encoding="utf-8", errors="replace") as file:
                return file.read()

        elif file_extension in (".xlsx", ".xls", ".ods"):
            import pandas as pd

            sheets = pd.read_excel(file_path, sheet_name=None, dtype=str)
            blocks = []
            for sheet_name, df in sheets.items():
                df = df.fillna("")
                blocks.append(f"--- Hoja: {sheet_name} ---\n{df.to_csv(index=False)}")
            return "\n\n".join(blocks)

        elif file_extension == ".docx":
            from docx import Document as DocxDocument
            
            doc = DocxDocument(file_path)
            parts = [p.text for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    parts.append(" | ".join(cell.text.strip() for cell in row.cells))
            return "\n".join(parts)

        else:
            raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, f"File format not supported for extraction: {file_extension}")

    @staticmethod
    def _mark_extraction_error(session: Session, document: DocumentModel) -> bool:
        """Return whether ERROR was committed while retaining the current document lock."""

        document_id = document.document_id
        try:
            DocumentRepository.update_status(session, document, ProcessStatus.ERROR)
            session.commit()
            return True
        
        except Exception:
            session.rollback()
            logger.exception(f"The ERROR state could not be saved. document_id={document_id}")
            return False

