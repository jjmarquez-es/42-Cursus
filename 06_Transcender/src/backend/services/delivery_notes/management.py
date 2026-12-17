"""Delivery note CRUD operations with permissions, transactions, and notifications."""

import logging
from datetime import date, datetime, timezone
from typing import Literal, NoReturn, get_args
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import DBAPIError
from sqlmodel import Session

from domain.delivery_note import DeliveryNote
from domain.enums import ProcessStatus
from domain.user import DOCUMENT_READ_ROLES, DOCUMENT_MANAGE_ROLES, User

from services.delivery_notes.contracts import (
    CreateDeliveryNoteRequest,
    ReplaceDeliveryNoteRequest,
    DeliveryNoteResponse,
    DeliveryNoteListResponse,
    DeliveryNoteSortField )
from services.notifications.notification import NotificationService

from repository.db_models import DeliveryNoteModel, DocumentModel
from repository.repositories.delivery_note import DeliveryNoteRepository
from repository.repositories.company import CompanyRepository
from repository.repositories.document import DocumentRepository
from repository.repositories.user import UserRepository


logger = logging.getLogger(__name__)


class DeliveryNoteManagement:
    """Manage delivery notes through application-level operations."""

    # READ OPERATIONS

    @staticmethod
    def get_delivery_note(session: Session, actor: User, delivery_id: UUID) -> DeliveryNoteResponse:
        """Retrieve one delivery note after checking read permissions."""

        try:
            DeliveryNoteManagement._require_reader(actor)

            delivery_note_model = DeliveryNoteRepository.get_by_id(session, delivery_id)
            if delivery_note_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Delivery note not found.")

            delivery_note   = DeliveryNote.model_validate(delivery_note_model)
            response        = DeliveryNoteResponse.model_validate(delivery_note)
            return response

        except HTTPException:
            session.rollback()
            raise
        except DBAPIError as error:
            session.rollback()
            DeliveryNoteManagement._raise_database_error(error)
        except Exception as error:
            session.rollback()
            logger.exception(f"Could not retrieve delivery note. actor_id={actor.user_id} delivery_id={delivery_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error") from error

    @staticmethod
    def list_delivery_notes(
        session:        Session,
        actor:          User,
        search_term:    str | None = None,
        supplier_id:    UUID | None = None,
        receiver_id:    UUID | None = None,
        start_date:     date | None = None,
        end_date:       date | None = None,
        skip:           int = 0,
        limit:          int = 20,
        sort_by:        DeliveryNoteSortField = "delivery_date",
        sort_order:     Literal["asc", "desc"] = "desc",
    ) -> DeliveryNoteListResponse:
        """Return filtered, ordered, and paginated delivery notes."""

        try:
            DeliveryNoteManagement._require_reader(actor)

            DeliveryNoteManagement._validate_search_options(start_date, end_date, skip, limit, sort_by, sort_order)

            (delivery_note_models, total) = DeliveryNoteRepository.search(
                session         = session,
                search_term     = search_term,
                supplier_id     = supplier_id,
                receiver_id     = receiver_id,
                start_date      = start_date,
                end_date        = end_date,
                skip            = skip,
                limit           = limit,
                sort_by         = sort_by,
                sort_order      = sort_order,
            )

            delivery_notes  = [ DeliveryNote.model_validate(model) for model in delivery_note_models ] 
            items           = [ DeliveryNoteResponse.model_validate(item) for item in delivery_notes ] 
            response        = DeliveryNoteListResponse(items=items, total=total, skip=skip, limit=limit)
            return response

        except HTTPException:
            session.rollback()
            raise
        except DBAPIError as error:
            session.rollback()
            DeliveryNoteManagement._raise_database_error(error)
        except Exception as error:
            session.rollback()
            logger.exception(f"Could not list delivery notes. actor_id={actor.user_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error") from error

    # CREATION

    @staticmethod
    def create_delivery_note(session: Session, actor: User, data: CreateDeliveryNoteRequest) -> DeliveryNoteResponse:
        """Create a delivery note without an associated file."""

        try:
            actor = DeliveryNoteManagement._require_manager_for_update(session, actor)

            DeliveryNoteManagement._require_companies(session, data.supplier_id, data.receiver_id)
            DeliveryNoteManagement._require_unique_reference(session, data.supplier_id, data.delivery_reference_number)

            # Contract field names match the repository parameters.
            delivery_note_model = DeliveryNoteRepository.create(session, document_id=None, **data.model_dump())

            delivery_note   = DeliveryNote.model_validate(delivery_note_model)
            response        = DeliveryNoteResponse.model_validate(delivery_note)
            reference       = f"{delivery_note.delivery_reference_number} ({delivery_note.delivery_id})"

            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except DBAPIError as error:
            session.rollback()
            DeliveryNoteManagement._raise_database_error(error)
        except Exception as error:
            session.rollback()
            logger.exception(f"Could not create delivery note. actor_id={actor.user_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error") from error

        NotificationService.notify_document_change(actor.email, "Delivery note created", reference)
        return response

    # COMPLETE REPLACEMENT

    @staticmethod
    def replace_delivery_note(session: Session, actor: User, delivery_id: UUID, data: ReplaceDeliveryNoteRequest) -> DeliveryNoteResponse:
        """Replace all editable data of an existing delivery note."""

        try:
            actor = DeliveryNoteManagement._require_manager_for_update(session, actor)

            delivery_note_model = DeliveryNoteRepository.get_by_id_for_update(session, delivery_id)
            if delivery_note_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Delivery note not found.")

            delivery_note   = DeliveryNote.model_validate(delivery_note_model)
            replacement     = data.model_dump()
            current_data    = delivery_note.model_dump(include=set(replacement))

            # Avoid updating timestamps or sending notifications when nothing changes.
            if current_data == replacement:
                response = DeliveryNoteResponse.model_validate(delivery_note)
                session.commit()
                return response

            DeliveryNoteManagement._require_companies(session, data.supplier_id, data.receiver_id)
            DeliveryNoteManagement._require_unique_reference(session, data.supplier_id, data.delivery_reference_number, delivery_id)

            updated_model   = DeliveryNoteRepository.update(session, delivery_note_model, replacement)
            updated_note    = DeliveryNote.model_validate(updated_model)
            response        = DeliveryNoteResponse.model_validate(updated_note)
            reference       = f"{updated_note.delivery_reference_number} ({updated_note.delivery_id})"

            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except DBAPIError as error:
            session.rollback()
            DeliveryNoteManagement._raise_database_error(error)
        except Exception as error:
            session.rollback()
            logger.exception(f"Could not replace delivery note. actor_id={actor.user_id} delivery_id={delivery_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error") from error

        NotificationService.notify_document_change(actor.email, "Delivery note updated", reference)
        return response

    # DELETION

    @staticmethod
    def delete_delivery_note(session: Session, actor: User, delivery_id: UUID) -> None:
        """Delete a delivery note while preserving its associated document."""

        try:
            actor = DeliveryNoteManagement._require_manager_for_update(session, actor)

            (delivery_note_model, document_model) = DeliveryNoteManagement._get_delivery_note_for_delete(session, delivery_id)

            reference = f"{delivery_note_model.delivery_reference_number} ({delivery_id})"

            DeliveryNoteRepository.delete(session, delivery_note_model)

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
            DeliveryNoteManagement._raise_database_error(error)
        except Exception as error:
            session.rollback()
            logger.exception(f"Could not delete delivery note. actor_id={actor.user_id} delivery_id={delivery_id}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error") from error

        NotificationService.notify_document_change(actor.email, "Delivery note deleted", reference)

    # PERMISSIONS

    @staticmethod
    def _require_reader(actor: User) -> None:
        """Require an active user with global delivery note read permissions."""

        if not actor.is_active or actor.role not in DOCUMENT_READ_ROLES:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions to read delivery notes.")

    @staticmethod
    def _require_manager(actor: User) -> None:
        """Require an active administrator or document manager."""
        
        if not actor.is_active or actor.role not in DOCUMENT_MANAGE_ROLES:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions to manage delivery notes.")

    @staticmethod
    def _require_manager_for_update(session: Session, actor: User) -> User:
        """Lock the actor and recheck current management permissions."""

        DeliveryNoteManagement._require_manager(actor)

        actor_model = UserRepository.get_by_id_for_update(session, actor.user_id)
        if actor_model is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions to manage delivery notes.")

        current_actor = User.model_validate(actor_model)
        DeliveryNoteManagement._require_manager(current_actor)
        return current_actor

    # COMPANY AND REFERENCE VALIDATION

    @staticmethod
    def _require_companies(session: Session, supplier_id: UUID, receiver_id: UUID) -> None:
        """Require both related companies to exist."""

        supplier = CompanyRepository.get_by_id(session, supplier_id)
        if supplier is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Supplying company not found.")

        receiver = CompanyRepository.get_by_id(session, receiver_id)
        if receiver is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Receiving company not found.")

    @staticmethod
    def _require_unique_reference(
        session:                    Session,
        supplier_id:                UUID,
        delivery_reference_number:  str,
        delivery_id:                UUID | None = None,
    ) -> None:
        """Reject a business reference belonging to another delivery note."""

        existing_note = DeliveryNoteRepository.get_by_supplier_and_reference(session, supplier_id, delivery_reference_number)
        if existing_note is not None and existing_note.delivery_id != delivery_id:
            raise HTTPException(status.HTTP_409_CONFLICT, "A delivery note with this reference already exists for the supplying company.")

    # DELETION LOCKS

    @staticmethod
    def _get_delivery_note_for_delete(session: Session, delivery_id: UUID) -> tuple[DeliveryNoteModel, DocumentModel | None]:
        """Acquire locks in document-then-delivery-note order and recheck the link."""

        # Initial lookup only discovers the immutable document association.
        initial_note = DeliveryNoteRepository.get_by_id(session, delivery_id)
        if initial_note is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Delivery note not found.")

        document_id = initial_note.document_id
        document_model: DocumentModel | None = None

        if document_id is not None:
            document_model = DocumentRepository.get_by_id_for_update(session, document_id)
            if document_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Associated document not found.")

        # Refresh the delivery note after acquiring its lock.
        delivery_note_model = DeliveryNoteRepository.get_by_id_for_update(session, delivery_id)
        if delivery_note_model is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Delivery note not found.")
        if delivery_note_model.document_id != document_id:
            raise HTTPException(status.HTTP_409_CONFLICT, "The delivery note document association changed. Retry later.")
        if document_model is not None and document_model.status == ProcessStatus.IN_PROGRESS:
            raise HTTPException(status.HTTP_409_CONFLICT, "The associated document is being processed. Retry later.")

        return (delivery_note_model, document_model)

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

        if sort_by not in get_args(DeliveryNoteSortField):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unsupported delivery note sort field.")

        if sort_order not in ("asc", "desc"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "sort_order must be asc or desc.")

    # DATABASE ERRORS

    @staticmethod
    def _raise_database_error(error: DBAPIError) -> NoReturn:
        """Translate expected database conflicts into public HTTP errors."""

        constraint_name = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
        error_code      = getattr(error.orig, "pgcode", None)

        if constraint_name == "uq_delivery_supplier_reference":
            raise HTTPException(status.HTTP_409_CONFLICT, "A delivery note with this reference already exists for the supplying company.") from None

        if error_code == "55P03":
            raise HTTPException(status.HTTP_409_CONFLICT, "The document is being processed. Retry later.") from None

        if error_code == "23503":
            raise HTTPException(status.HTTP_409_CONFLICT, "Related data changed or is still referenced. Refresh the data and retry.") from None

        logger.exception("Database error during delivery note management.")
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error") from error
