"""Coordinate structured imports, validation, and atomic persistence."""

import logging
from typing import Any
from uuid import UUID

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlmodel import Session

from domain.user import User
from domain.enums import CompanyType

from services.documents.contracts import InvoiceImport, ImportRecord, ValidatedRecord, RecordError
from services.documents.import_data.validator import ImportValidator
from services.notifications.notification import NotificationService

from services.core.config import settings

from repository.db_models import CompanyModel, DeliveryNoteModel, InvoiceModel
from repository.repositories.company import CompanyRepository
from repository.repositories.delivery_note import DeliveryNoteRepository
from repository.repositories.invoice import InvoiceRepository

from infra.documents.import_parsers import import_parsers, ImportRecordLimitExceeded, MAX_IMPORT_RECORDS
from infra.security.encryption import encryption_service

logger = logging.getLogger(__name__)

PreparedRecord = tuple[ImportRecord, UUID, UUID]

MAX_IMPORT_SIZE = settings.MAX_IMPORT_SIZE
SUPPORTED_FORMATS = settings.SUPPORTED_FORMATS
SUPPORTED_ENTITIES = settings.SUPPORTED_ENTITIES


class ImportService:
    """Validate and persist complete import batches without keeping instance state."""

    @staticmethod
    async def execute(session:	Session, actor:	User, file: UploadFile, file_format: str, entity_type: str) -> dict[str, Any]:
        """Import the complete batch in one transaction and notify after commit."""

        try:
            ImportService._validate_options(file_format, entity_type)

            content = await ImportService._read_content(file)
            records = ImportService._parse_content(content, file_format, entity_type)

            valid_records, errors = ImportValidator.validate_records(records, entity_type)
            errors.extend(ImportValidator.validate_internal_duplicates(records=valid_records, entity_type=entity_type))

            ImportService._raise_validation_errors(errors)

            prepared_records, errors = ImportService._prepare_records(session, valid_records)
            ImportService._raise_validation_errors(errors)

            imported_ids: list[str] = []
            for record, issuer_id, receiver_id in prepared_records:
                imported_id = ImportService._persist_record(session, record, issuer_id, receiver_id)
                imported_ids.append(str(imported_id))

            ids_field = "invoice_ids" if entity_type == "invoices" else "delivery_note_ids"

            # Prepare the response before committing the complete batch.
            response = {
                "status":			"completed",
                "entity_type":		entity_type,
                "total_records":	len(records),
                "imported":			len(imported_ids),
                "document_id":		None,
                ids_field:			imported_ids,
            }

            actor_id = actor.user_id
            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except IntegrityError as error:
            session.rollback()

            constraint_name = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
            if constraint_name not in ("uq_invoice_emitter_number", "uq_delivery_supplier_reference"):
                logger.exception(f"Database constraint prevented structured import. actor_id={actor.user_id} entity_type={entity_type} file_format={file_format}")

            raise HTTPException(status.HTTP_409_CONFLICT, "A database constraint prevented the import. No records were imported.") from error

        except SQLAlchemyError as error:
            session.rollback()
            logger.exception(f"Database error during structured import. actor_id={actor.user_id} entity_type={entity_type} file_format={file_format}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Database error during structured import.") from error

        except Exception as error:
            session.rollback()
            logger.exception(f"Unexpected error during structured import. actor_id={actor.user_id} entity_type={entity_type} file_format={file_format}")
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error during structured import.") from error

        finally:
            try:
                await file.close()
            except Exception:
                logger.exception(f"Could not close import file. actor_id={actor.user_id} entity_type={entity_type} file_format={file_format}")

        logger.info(f"Structured import completed: actor={actor_id} entity={entity_type} format={file_format} imported={len(imported_ids)}")

        # Notify after the complete batch has been committed.        
        # A notification failure must not invalidate an already committed import.
        try:
            if entity_type == "invoices":
                action      = "Invoice import completed"
                reference   = f"{response['imported']} invoices imported"
            else:
                action      = "Delivery note import completed"
                reference   = f"{response['imported']} delivery notes imported"

            await NotificationService.notify_document_change_async(actor.email, action, reference)

        except Exception:
            logger.exception("Notification failed after committed import. " "actor_id=%s entity_type=%s imported=%s",actor_id,entity_type,response["imported"],)

        return response

    @staticmethod
    def _validate_options(file_format: str, entity_type: str) -> None:
        """Reject unsupported import formats and entity types."""

        if file_format not in SUPPORTED_FORMATS:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unsupported import format.")
        if entity_type not in SUPPORTED_ENTITIES:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unsupported entity type.")

    @staticmethod
    async def _read_content(file: UploadFile) -> bytes:
        """Read the upload while enforcing the existing file size limit."""

        content = await file.read(MAX_IMPORT_SIZE + 1)

        if not content:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "The uploaded file is empty.")
        if len(content) > MAX_IMPORT_SIZE:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Maximum import file size exceeded.")

        return content

    @staticmethod
    def _parse_content(content:	bytes, file_format: str, entity_type: str) -> list[tuple[int, dict[str, Any]]]:
        """Parse structured records and translate parsing failures to HTTP errors."""

        try:
            records = import_parsers.parse_structured_content(
                content		= content,
                file_format	= file_format,
                entity_type	= entity_type,
                max_records	= MAX_IMPORT_RECORDS,
            )
        except ImportRecordLimitExceeded as error:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, str(error)) from error
        except ValueError as error:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error

        if not records:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "The file contains no records.")
        return records

    @staticmethod
    def _record_error(row_number: int, field: str, code: str, message: str) -> RecordError:
        """Build a validation error associated with one input row and field."""

        return {
            "row": row_number,
            "errors": [{
                "field":	field,
                "code":		code,
                "message":	message}]}

    @staticmethod
    def _raise_validation_errors(errors: list[RecordError]) -> None:
        """Reject the complete batch when any record validation errors exist."""

        if errors:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                {
                    "message":		"Import validation failed. No records were imported.",
                    "total_errors":	sum(len(item["errors"]) for item in errors),
                    "errors":		errors,
                })

    @staticmethod
    def _prepare_records(session: Session, records:	list[ValidatedRecord]) -> tuple[list[PreparedRecord], list[RecordError]]:
        """Resolve companies and detect existing documents before persisting records."""

        prepared_records: list[PreparedRecord] 	= []
        errors: list[RecordError] 				= []
        company_cache: dict[str, CompanyModel] = {}

        for row_number, record in records:
            if isinstance(record, InvoiceImport):
                issuer_cif		= record.emitter_cif
                issuer_field	= "emitter_cif"
                reference_field	= "invoice_number"
            else:
                issuer_cif		= record.supplier_cif
                issuer_field	= "supplier_cif"
                reference_field	= "delivery_reference_number"

            company_ids: dict[str, UUID] = {}

            for field, cif in ((issuer_field, issuer_cif), ("receiver_cif", record.receiver_cif)):
        
                if cif not in company_cache:
                    company = CompanyRepository.get_by_cif(session, cif)

                    if company is None:
                        company = CompanyRepository.create( session=session, cif=cif, business_name=encryption_service.encrypt_data(cif),
                            company_type=(
                                CompanyType.OWN
                                if field == "receiver_cif"
                                else CompanyType.SUPPLIER
                            ),)
                    company_cache[cif] = company

                company = company_cache[cif]

                if company.company_id is None:
                    raise RuntimeError("Stored company has no identifier.")

                company_ids[field] = company.company_id

            issuer_id	= company_ids[issuer_field]
            receiver_id	= company_ids["receiver_cif"]

            existing_document = ImportService._find_existing_document(session, record, issuer_id)
            if existing_document is not None:
                errors.append(ImportService._record_error(row_number, reference_field, "duplicate_in_database", "Document already exists in database."))
                continue

            prepared_records.append((record, issuer_id, receiver_id))

        return prepared_records, errors

    @staticmethod
    def _find_existing_document(session: Session, record: ImportRecord, issuer_id: UUID) -> InvoiceModel | DeliveryNoteModel | None:
        """Find an existing document using its issuer and business reference."""

        if isinstance(record, InvoiceImport):
            return InvoiceRepository.get_by_emitter_and_number(session, issuer_id, record.invoice_number)

        return DeliveryNoteRepository.get_by_supplier_and_reference(session, issuer_id, record.delivery_reference_number)

    @staticmethod
    def _persist_record(session: Session, record: ImportRecord, issuer_id: UUID, receiver_id: UUID) -> UUID:
        """Create and flush an invoice or delivery note without committing."""

        if isinstance(record, InvoiceImport):
            created = InvoiceRepository.create(
                session                     = session,
                emitter_id                  = issuer_id,
                receiver_id                 = receiver_id,
                invoice_number              = record.invoice_number,
                description                 = record.description,  # ADDED
                invoice_date                = record.invoice_date,
                operation_date              = record.operation_date,  # ADDED
                expiration_date             = record.expiration_date,
                invoice_base_amount         = record.invoice_base_amount,
                vat_percentage              = record.vat_percentage,
                vat_amount                  = record.vat_amount,
                total                       = record.total,
                document_id                 = None,
                purchase_order_reference    = record.purchase_order_reference,  # ADDED
                delivery_note_references    = record.delivery_note_references,  # ADDED
                lines                       = record.lines,  # ADDED
            )
            created_id = created.invoice_id

        else:
            created = DeliveryNoteRepository.create(
                session                     = session,
                supplier_id                 = issuer_id,
                receiver_id                 = receiver_id,
                delivery_reference_number   = record.delivery_reference_number,
                delivery_date               = record.delivery_date,
                delivery_base_amount        = record.delivery_base_amount,
                vat_percentage              = record.vat_percentage,
                vat_amount                  = record.vat_amount,
                total                       = record.total,
                document_id                 = None,
            )
            created_id = created.delivery_id

        if created_id is None:
            raise RuntimeError("Inserted document has no identifier.")

        return created_id
    
