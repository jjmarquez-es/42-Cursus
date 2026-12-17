"""Invoice CRUD operations with permissions, transactions, and notifications."""

import logging
from datetime import date, datetime, timezone
from typing import Literal, NoReturn, get_args
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import DBAPIError
from sqlmodel import Session

from domain.enums import ProcessStatus
from domain.invoice import Invoice
from domain.user import DOCUMENT_READ_ROLES, DOCUMENT_MANAGE_ROLES, User

from services.invoices.contracts import CreateInvoiceRequest, ReplaceInvoiceRequest, InvoiceResponse, InvoiceListResponse, InvoiceSortField
from services.notifications.notification import NotificationService

from repository.db_models import InvoiceModel, DocumentModel
from repository.repositories.invoice import InvoiceRepository
from repository.repositories.company import CompanyRepository
from repository.repositories.document import DocumentRepository
from repository.repositories.user import UserRepository


logger = logging.getLogger(__name__)


class InvoiceManagement:
    """Manage invoices and their lines through application-level operations."""

    # READ OPERATIONS

    @staticmethod
    def get_invoice(session: Session, actor: User, invoice_id: UUID) -> InvoiceResponse:
        """Retrieve one invoice after checking read permissions."""

        try:
            InvoiceManagement._require_reader(actor)

            invoice_model = InvoiceRepository.get_by_id(session, invoice_id)
            if invoice_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Invoice not found.")

            invoice     = Invoice.model_validate(invoice_model)
            response	= InvoiceResponse.model_validate(invoice)
            return response

        except HTTPException:
            session.rollback()
            raise
        except DBAPIError as error:
            session.rollback()
            InvoiceManagement._raise_database_error(error)
        except Exception as error:
            session.rollback()
            logger.exception(f"Could not retrieve invoice. actor_id={actor.user_id} invoice_id={invoice_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error") from error

    @staticmethod
    def list_invoices(
        session:        Session,
        actor:          User,
        search_term:    str | None = None,
        emitter_id:     UUID | None = None,
        receiver_id:    UUID | None = None,
        start_date:     date | None = None,
        end_date:       date | None = None,
        skip:           int = 0,
        limit:          int = 20,
        sort_by:        InvoiceSortField = "invoice_date",
        sort_order:     Literal["asc", "desc"] = "desc",
    ) -> InvoiceListResponse:
        """Return filtered, ordered, and paginated invoices."""

        try:
            InvoiceManagement._require_reader(actor)

            InvoiceManagement._validate_search_options(start_date, end_date, skip, limit, sort_by, sort_order)

            (invoice_models, total) = InvoiceRepository.search(
                session         = session,
                search_term     = search_term,
                emitter_id      = emitter_id,
                receiver_id     = receiver_id,
                start_date      = start_date,
                end_date        = end_date,
                skip            = skip,
                limit           = limit,
                sort_by         = sort_by,
                sort_order      = sort_order,
            )
            invoices	= [ Invoice.model_validate(invoice_model) for invoice_model in invoice_models ]
            items 		= [ InvoiceResponse.model_validate(invoice) for invoice in invoices ]
            response 	= InvoiceListResponse(items=items, total=total, skip=skip, limit=limit)
            return response

        except HTTPException:
            session.rollback()
            raise
        except DBAPIError as error:
            session.rollback()
            InvoiceManagement._raise_database_error(error)
        except Exception as error:
            session.rollback()
            logger.exception(f"Could not list invoices. actor_id={actor.user_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error") from error

    # CREATION

    @staticmethod
    def create_invoice(session: Session, actor: User, data: CreateInvoiceRequest) -> InvoiceResponse:
        """Create an invoice and its lines in one transaction."""

        try:
            actor = InvoiceManagement._require_manager_for_update(session, actor)

            InvoiceManagement._require_companies(session, data.emitter_id,  data.receiver_id)
            InvoiceManagement._require_unique_reference(session, data.emitter_id, data.invoice_number)

            # Contract field names match the repository parameters.
            # model_dump() includes every amount and the complete line data.
            invoice_model = InvoiceRepository.create(session, document_id=None, **data.model_dump())

            invoice     = Invoice.model_validate(invoice_model)
            response    = InvoiceResponse.model_validate(invoice)
            reference   = f"{invoice.invoice_number} ({invoice.invoice_id})"
            
            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except DBAPIError as error:
            session.rollback()
            InvoiceManagement._raise_database_error(error)
        except Exception as error:
            session.rollback()
            logger.exception(f"Could not create invoice. actor_id={actor.user_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR,  "Internal server error") from error

        NotificationService.notify_document_change(actor.email, "Invoice created", reference)
        return response

    # COMPLETE REPLACEMENT

    @staticmethod
    def replace_invoice(session: Session, actor: User, invoice_id: UUID, data: ReplaceInvoiceRequest) -> InvoiceResponse:
        """Replace all editable invoice data, including the complete line list."""

        try:
            actor = InvoiceManagement._require_manager_for_update(session, actor)

            invoice_model = InvoiceRepository.get_by_id_for_update(session, invoice_id)
            if invoice_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Invoice not found.")

            invoice         = Invoice.model_validate(invoice_model)
            replacement     = data.model_dump()
            current_data    = invoice.model_dump(include=set(replacement))

            # Compare public values, including line order and references.
            # Internal line IDs do not participate in this comparison.
            if current_data == replacement:
                response = InvoiceResponse.model_validate(invoice)
                session.commit()
                return response

            InvoiceManagement._require_companies(session, data.emitter_id, data.receiver_id)
            InvoiceManagement._require_unique_reference(session, data.emitter_id, data.invoice_number, invoice_id)

            updated_invoice_model 	= InvoiceRepository.update(session, invoice_model, replacement)
            updated_invoice 		= Invoice.model_validate(updated_invoice_model)
            response 				= InvoiceResponse.model_validate(updated_invoice)
            reference = f"{updated_invoice.invoice_number} ({updated_invoice.invoice_id})"

            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except DBAPIError as error:
            session.rollback()
            InvoiceManagement._raise_database_error(error)
        except Exception as error:
            session.rollback()
            logger.exception(f"Could not replace invoice. actor_id={actor.user_id} invoice_id={invoice_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error") from error

        NotificationService.notify_document_change(actor.email, "Invoice updated", reference)
        return response

    # DELETION

    @staticmethod
    def delete_invoice(session: Session, actor: User, invoice_id: UUID) -> None:
        """Delete an invoice while preserving its associated document."""

        try:
            actor = InvoiceManagement._require_manager_for_update(session, actor)

            (invoice_model, document_model) = InvoiceManagement._get_invoice_for_delete(session, invoice_id)

            reference = f"{invoice_model.invoice_number} ({invoice_id})"
            
            InvoiceRepository.delete(session, invoice_model)

            # Preserve the encrypted file and allow the document to be reviewed and confirmed again.
            if document_model is not None and document_model.status == ProcessStatus.COMPLETED:
                document_model.updated_at = datetime.now(timezone.utc)
                DocumentRepository.update_status(session, document_model, ProcessStatus.EXTRACTED)

            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except DBAPIError as error:
            session.rollback()
            InvoiceManagement._raise_database_error(error)
        except Exception as error:
            session.rollback()
            logger.exception(f"Could not delete invoice. actor_id={actor.user_id} invoice_id={invoice_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error") from error

        NotificationService.notify_document_change(actor.email, "Invoice deleted", reference)

    # PERMISSIONS

    @staticmethod
    def _require_reader(actor: User) -> None:
        """Require an active user with global invoice read permissions."""

        if not actor.is_active or actor.role not in DOCUMENT_READ_ROLES:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions to read invoices.")

    @staticmethod
    def _require_manager(actor: User) -> None:
        """Require an active administrator or document manager."""

        if not actor.is_active or actor.role not in DOCUMENT_MANAGE_ROLES:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions to manage invoices.")

    @staticmethod
    def _require_manager_for_update(session: Session, actor: User) -> User:
        """Lock the actor and recheck current management permissions."""

        InvoiceManagement._require_manager(actor)
        
        actor_model = UserRepository.get_by_id_for_update(session, actor.user_id)
        if actor_model is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions to manage invoices.")

        current_actor = User.model_validate(actor_model)
        InvoiceManagement._require_manager(current_actor)
        return current_actor

    # COMPANY AND REFERENCE VALIDATION

    @staticmethod
    def _require_companies(session: Session, emitter_id: UUID, receiver_id: UUID) -> None:
        """Require both related companies to exist."""

        emitter = CompanyRepository.get_by_id(session, emitter_id)
        if emitter is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Issuing company not found.")

        receiver = CompanyRepository.get_by_id(session, receiver_id)
        if receiver is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Receiving company not found.")

    @staticmethod
    def _require_unique_reference(session: Session, emitter_id:	UUID, invoice_number: str, invoice_id: UUID | None = None) -> None:
        """Reject a business reference belonging to another invoice."""

        existing_invoice = InvoiceRepository.get_by_emitter_and_number(session, emitter_id, invoice_number)
        if existing_invoice is not None and existing_invoice.invoice_id != invoice_id:
            raise HTTPException(status.HTTP_409_CONFLICT, "An invoice with this number already exists for the issuing company.")

    # DELETION LOCKS

    @staticmethod
    def _get_invoice_for_delete(session: Session, invoice_id: UUID) -> tuple[InvoiceModel, DocumentModel | None]:
        """Acquire locks in document-then-invoice order and recheck the link."""

        # Initial lookup only discovers the immutable document association.
        initial_invoice = InvoiceRepository.get_by_id(session, invoice_id)
        if initial_invoice is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Invoice not found.")

        document_id 	= initial_invoice.document_id
        document_model 	= None

        if document_id is not None:
            document_model = DocumentRepository.get_by_id_for_update(session, document_id)
            if document_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Associated document not found.")

        # Refresh the invoice after acquiring its lock.
        invoice_model = InvoiceRepository.get_by_id_for_update(session, invoice_id)
        if invoice_model is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Invoice not found.")
        if invoice_model.document_id != document_id:
            raise HTTPException(status.HTTP_409_CONFLICT, "The invoice document association changed. Retry later.")
        if document_model is not None and document_model.status == ProcessStatus.IN_PROGRESS:
            raise HTTPException(status.HTTP_409_CONFLICT, "The associated document is being processed. Retry later.")

        return (invoice_model, document_model)

    # SEARCH VALIDATION

    @staticmethod
    def _validate_search_options(
        start_date: date | None,
        end_date:   date | None,
        skip:       int,
        limit:      int,
        sort_by:    str,
        sort_order: str,
    ) -> None:
        """Validate search boundaries and supported ordering."""

        if start_date is not None and end_date is not None and start_date > end_date:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Start date cannot be later than end date.")

        if skip < 0 or not 1 <= limit <= 100:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "skip must be nonnegative and limit must be between 1 and 100.")

        if sort_by not in get_args(InvoiceSortField):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unsupported invoice sort field.")

        if sort_order not in ("asc", "desc"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "sort_order must be asc or desc.")

    # DATABASE ERRORS

    @staticmethod
    def _raise_database_error(error: DBAPIError) -> NoReturn:
        """Translate expected database conflicts into public HTTP errors."""

        constraint_name = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
        error_code 		= getattr(error.orig, "pgcode", None)

        if constraint_name == "uq_invoice_emitter_number":
            raise HTTPException(status.HTTP_409_CONFLICT, "An invoice with this number already exists for the issuing company.") from None

        if error_code == "55P03":
            raise HTTPException(status.HTTP_409_CONFLICT, "The document is being processed. Retry later.") from None

        if error_code == "23503":
            raise HTTPException(status.HTTP_409_CONFLICT, "Related data changed or is still referenced. Refresh the data and retry.") from None

        logger.exception("Database error during invoice management.")
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error") from error

