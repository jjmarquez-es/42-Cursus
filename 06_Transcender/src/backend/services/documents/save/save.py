"""Secure persistence of confirmed documents using field-level encryption."""

import logging
from datetime import date
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlmodel import Session

from domain.enums import CompanyType, DocumentType, ProcessStatus
from domain.user import User

from services.documents.contracts import InvoiceSavePayload, DeliveryNoteSavePayload
from services.documents.managment import DocumentAccessControl
from services.notifications.notification import NotificationService

from repository.db_models import CompanyModel, DocumentModel
from repository.repositories.document import DocumentRepository
from repository.repositories.company import CompanyRepository
from repository.repositories.invoice import InvoiceRepository
from repository.repositories.delivery_note import DeliveryNoteRepository

from infra.security.encryption import encryption_service


logger = logging.getLogger(__name__)


class DocumentSaveService:
    """Validate and persist confirmed documents, then notify after commit."""

    @staticmethod
    async def execute(session: Session, actor: User, file_id: UUID, payload: InvoiceSavePayload | DeliveryNoteSavePayload) -> dict[str, str]:
        """Save confirmed document data with encrypted company names."""
        try:
            # Lock the document until commit or rollback.
            target_document = DocumentRepository.get_by_id_for_update(session, file_id)
            if target_document is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")

            # Check access permissions for the document.
            DocumentAccessControl.require_access(target_document, actor)

            # Allow confirmation only after extraction.
            if target_document.status != ProcessStatus.EXTRACTED:
                raise HTTPException(status.HTTP_409_CONFLICT, "Only extracted documents can be confirmed and saved.")

            # Validate the document type before performing writes.
            if payload.document_type not in (DocumentType.INVOICE, DocumentType.DELIVERY_NOTE):
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unsupported document type.")

            # Retrieve or create the issuing company.
            emitter_company = DocumentSaveService._get_or_create_company(session, payload.emitter_cif, payload.emitter_name,CompanyType.SUPPLIER)

            # Retrieve or create the receiving company.
            receiver_company = DocumentSaveService._get_or_create_company(session, payload.receiver_cif, payload.receiver_name,CompanyType.OWN)

            # Create the invoice or delivery note within the current transaction.
            DocumentSaveService._persist_confirmed_document(session, target_document, emitter_company, receiver_company, payload)

            # Persist the confirmed type and complete document processing.
            target_document.document_type = payload.document_type
            DocumentRepository.update_status(session, target_document, ProcessStatus.COMPLETED)

            # Prepare the response before committing the transaction.
            document_id = str(file_id)
            response = {
                "status":		"success",
                "message":		"Data encrypted and successfully stored in the database.",
                "document_id":	document_id,
            }
            session.commit()
        except HTTPException:
            session.rollback()
            raise

        # Handle known unique constraint violations.
        except IntegrityError as error:
            session.rollback()

            constraint_name = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
            if constraint_name == "companies_cif_key":
                raise HTTPException(status.HTTP_409_CONFLICT, "A company was registered concurrently with the same CIF. Retry saving the document.") from None
            if constraint_name == "uq_invoice_emitter_number":
                raise HTTPException(status.HTTP_409_CONFLICT, "An invoice with this number already exists for the issuing company.") from None
            if constraint_name == "uq_delivery_supplier_reference":
                raise HTTPException(status.HTTP_409_CONFLICT, "A delivery note with this reference already exists for the supplier.") from None
            if constraint_name in ("invoices_document_id_key", "delivery_notes_document_id_key"):
                raise HTTPException(status.HTTP_409_CONFLICT, "This document already has an associated record.") from None

            logger.exception(f"Database constraint error while saving document. file_id={file_id} actor_id={actor.user_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error") from error

        # Handle other database errors separately.
        except DBAPIError as error:
            session.rollback()
            # Report a conflict when the document is already locked.
            if getattr(error.orig, "pgcode", None) == "55P03":
                raise HTTPException(status.HTTP_409_CONFLICT, "The document is being processed. Retry later.") from None

            logger.exception(f"Database error while saving document. file_id={file_id} actor_id={actor.user_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error") from error
        except Exception:
            session.rollback()
            logger.exception(f"Unexpected error while saving document. file_id={file_id} actor_id={actor.user_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error")

        # NOTIFICATION -> Notify after the document and its business record have been committed.
        if payload.document_type == DocumentType.INVOICE:
            action = "Invoice created from document"
        else:
            action = "Delivery note created from document"

        reference = f"{payload.document_id} | Document ID: {document_id}"
        await NotificationService.notify_document_change_async(actor.email, action, reference)
        return response
    

    @staticmethod
    def _get_or_create_company(session: Session, cif: str, business_name: str, company_type:  CompanyType) -> CompanyModel:
        """Retrieve a company by CIF or create it with an encrypted business name."""

        company = CompanyRepository.get_by_cif(session, cif)
        if not company:
            encrypted_business_name = encryption_service.encrypt_data(business_name)
            company = CompanyRepository.create(session, cif, encrypted_business_name, company_type)
        return company

    @staticmethod
    def _persist_confirmed_document(session: Session, document: DocumentModel, emitter_company: CompanyModel,         receiver_company: CompanyModel, payload: InvoiceSavePayload | DeliveryNoteSavePayload) -> None:
        """Create and flush the confirmed invoice or delivery note without committing."""

        document_date = payload.document_date or date.today()

        if isinstance(payload, InvoiceSavePayload):
            InvoiceRepository.create(
                session                     = session,
                document_id                 = document.document_id,
                emitter_id                  = emitter_company.company_id,
                receiver_id                 = receiver_company.company_id,
                invoice_number              = payload.document_id,
                description                 = payload.description,
                invoice_date                = document_date,
                operation_date              = payload.operation_date,
                expiration_date             = payload.expiration_date,
                invoice_base_amount         = payload.document_base_amount,
                vat_percentage              = payload.vat_percentage,
                vat_amount                  = payload.vat_amount,
                total                       = payload.total,
                purchase_order_reference    = payload.purchase_order_reference,
                delivery_note_references    = payload.delivery_note_references,
                lines                       = payload.lines,
            )
        elif isinstance(payload, DeliveryNoteSavePayload):
            DeliveryNoteRepository.create(
                session                     = session,
                document_id                 = document.document_id,
                supplier_id                 = emitter_company.company_id,
                receiver_id                 = receiver_company.company_id,
                delivery_reference_number   = payload.document_id,
                delivery_date               = document_date,
                delivery_base_amount        = payload.document_base_amount,
                vat_percentage              = payload.vat_percentage,
                vat_amount                  = payload.vat_amount,
                total                       = payload.total,
            )
        else:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unsupported document payload.")
