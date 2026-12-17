"""Document persistence queries and updates using the caller's database session."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, or_, update
from sqlalchemy.engine import Row
from sqlmodel import Session, select

from domain.enums import DocumentType, ProcessStatus
from domain.user import normalize_email

from repository.db_models import DocumentModel, DocumentDeletionModel, InvoiceModel, DeliveryNoteModel


class DocumentRepository:
    """Read and persist documents without committing the caller's transaction."""

    @staticmethod
    def get_by_id(session: Session, document_id: UUID) -> DocumentModel | None:
        """Find a document by ID."""
        return session.get(DocumentModel, document_id)

    @staticmethod
    def get_by_id_for_update(session: Session, document_id: UUID) -> DocumentModel | None:
        """Lock a document until commit or rollback, failing immediately if the row is busy."""

        statement = (select(DocumentModel).where(DocumentModel.document_id == document_id)
            .with_for_update(nowait=True)
            .execution_options(populate_existing=True))
        document_model = session.exec(statement).first()
        return document_model

    @staticmethod
    def get_by_hash(session: Session, file_hash: str) -> DocumentModel | None:
        """Find a document by its SHA-256 content hash."""

        statement = select(DocumentModel).where(DocumentModel.hash_sha256 == file_hash)
        return session.exec(statement).first()

    @staticmethod
    def get_by_owner(session: Session, owner_id: UUID) -> list[Row]:
        """Retrieve public metadata for all documents belonging to the specified owner."""

        reference = func.coalesce(InvoiceModel.invoice_number, DeliveryNoteModel.delivery_reference_number)
        statement = (select(
                DocumentModel.document_id,
                DocumentModel.filename,
                reference.label("reference"),
                DocumentModel.mime_type,
                DocumentModel.size_bytes,
                DocumentModel.document_type,
                DocumentModel.status,
                DocumentModel.received_at,
                DocumentModel.updated_at,
            )
            .select_from(DocumentModel)
            .outerjoin(InvoiceModel, InvoiceModel.document_id == DocumentModel.document_id)
            .outerjoin(DeliveryNoteModel, DeliveryNoteModel.document_id == DocumentModel.document_id)
            .where(DocumentModel.owner_id == owner_id)
            .order_by(DocumentModel.received_at, DocumentModel.document_id)
        )
        rows = list(session.exec(statement).all())
        return rows

    @staticmethod
    def create(
        session:		Session,
        filename:		str,
        storage_path:	str,
        mime_type:		str,
        size_bytes:		int,
        hash_sha256:	str,
        document_id:	UUID | None = None,
        owner_id:		UUID | None = None,
        document_type:	DocumentType = DocumentType.UNKNOWN,
        status:			ProcessStatus = ProcessStatus.PENDING,
    ) -> DocumentModel:
        """Create and flush a document record without committing."""

        new_document = DocumentModel(
            document_id		= document_id,
            owner_id		= owner_id,
            filename		= filename,
            storage_path	= storage_path,
            mime_type		= mime_type,
            size_bytes		= size_bytes,
            hash_sha256		= hash_sha256,
            document_type	= document_type,
            status			= status,
        )
        session.add(new_document)
        session.flush()
        return new_document

    @staticmethod
    def update_status(session: Session, document: DocumentModel, new_status: ProcessStatus) -> DocumentModel:
        """Set the document processing status and flush the change."""

        document.status = new_status

        session.add(document)
        session.flush()
        return document

    # ADVANCED SEARCH

    @staticmethod
    def search(
        session:			Session,
        owner_id:			UUID | None = None,
        skip:				int = 0,
        limit:				int = 20,
        search_term:		str | None = None,
        document_type:		DocumentType | None = None,
        status:				ProcessStatus | None = None,
        received_from:		datetime | None = None,
        received_before:	datetime | None = None,
        sort_by:			str = "received_at",
        sort_order:			str = "desc",
    ) -> tuple[list[Row], int]:
        """Search document rows and return the requested page with the total matching count."""

        # Use the invoice or delivery note reference, or NULL when neither exists.
        reference = func.coalesce(InvoiceModel.invoice_number, DeliveryNoteModel.delivery_reference_number)

        # Build the base query.
        statement = (
            select(
                DocumentModel.document_id,
                DocumentModel.filename,
                reference.label("reference"),
                DocumentModel.mime_type,
                DocumentModel.size_bytes,
                DocumentModel.document_type,
                DocumentModel.status,
                DocumentModel.received_at,
                DocumentModel.updated_at
            )
            .select_from(DocumentModel)
            # Include related data while retaining documents without an invoice or delivery note.
            .outerjoin(InvoiceModel, InvoiceModel.document_id == DocumentModel.document_id)
            .outerjoin(DeliveryNoteModel, DeliveryNoteModel.document_id == DocumentModel.document_id)
        )

        # Restrict results to the specified owner.
        if owner_id is not None:
            statement = statement.where(DocumentModel.owner_id == owner_id)

        # Search by filename or document reference.
        term = (search_term or "").strip()
        if term:
            escaped_term	= term.replace("/", "//").replace("%", "/%").replace("_", "/_")
            pattern			= f"%{escaped_term}%"

            statement = statement.where(or_(DocumentModel.filename.ilike(pattern, escape="/"),
                    reference.ilike(pattern, escape="/")))

        # Apply exact filters.
        if document_type is not None:
            statement = statement.where(DocumentModel.document_type == document_type)
        if status is not None:
            statement = statement.where(DocumentModel.status == status)

        # Apply the inclusive start and exclusive end of the time range.
        if received_from is not None:
            statement = statement.where(DocumentModel.received_at >= received_from)
        if received_before is not None:
            statement = statement.where(DocumentModel.received_at < received_before)

        # Count all matching rows before applying pagination.
        count_statement	= select(func.count()).select_from(statement.subquery())
        total			= session.exec(count_statement).one()	# Count all rows within the supplied access scope.

        # Map each allowed sort field to its database column.
        sort_columns = {
            "received_at":		DocumentModel.received_at,
            "filename":			DocumentModel.filename,
            "document_type":	DocumentModel.document_type,
            "status":			DocumentModel.status,
        }
        column	= sort_columns[sort_by]
        order	= column.asc() if sort_order == "asc" else column.desc()

        # Apply pagination with a stable document ID tie-breaker.
        statement = statement.order_by(order, DocumentModel.document_id).offset(skip).limit(limit)

        # Execute the query.
        rows = list(session.exec(statement).all())
        return (rows, total)

    @staticmethod
    def clear_deletion_notification_email(session: Session, email: str) -> None:
        """Remove the account email from pending document cleanup notifications."""

        statement = (update(DocumentDeletionModel)
            .where(DocumentDeletionModel.notification_email == normalize_email(email))
            .values(notification_email=None)
        )

        session.execute(statement)
        session.flush()