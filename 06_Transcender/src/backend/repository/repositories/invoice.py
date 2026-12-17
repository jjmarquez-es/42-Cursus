"""Invoice persistence queries and CRUD operations without transaction commits."""

from collections.abc import Sequence
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_
from sqlalchemy.engine import Row
from sqlalchemy.orm import selectinload
from sqlmodel import Session, select

from domain.document import normalize_document_text
from domain.invoice import InvoiceLine

from repository.db_models import InvoiceModel, InvoiceLineModel, CompanyModel, DocumentModel


class InvoiceRepository:
    """Read and persist invoices and their lines without committing transactions."""

    # LOOKUPS

    @staticmethod
    def get_by_id(session: Session, invoice_id: UUID) -> InvoiceModel | None:
        """Find an invoice by ID using the configured relationship loading."""
        invoice_model = session.get(InvoiceModel, invoice_id)
        return invoice_model

    @staticmethod
    def get_by_id_for_update(session: Session, invoice_id: UUID) -> InvoiceModel | None:
        """Lock and refresh an invoice and load its current detail lines."""

        statement = (select(InvoiceModel).where(InvoiceModel.invoice_id == invoice_id)
            .options(selectinload(InvoiceModel.lines))
            .with_for_update()
            .execution_options(populate_existing=True))
        invoice_model = session.exec(statement).first()
        return invoice_model

    @staticmethod
    def get_by_number(session: Session, invoice_number: str) -> InvoiceModel | None:
        """Return the first matching invoice without restricting its issuer."""
        statement = select(InvoiceModel).where(InvoiceModel.invoice_number == invoice_number)
        invoice_model = session.exec(statement).first()
        return invoice_model

    @staticmethod
    def get_by_emitter_and_number(session: Session, emitter_id: UUID, invoice_number: str) -> InvoiceModel | None:
        """Find an invoice by its issuer and business reference."""
        statement = select(InvoiceModel).where(
            InvoiceModel.emitter_id == emitter_id, 
            InvoiceModel.invoice_number == invoice_number)
        invoice_model = session.exec(statement).first()
        return invoice_model

    # SEARCH

    @staticmethod
    def search(
        session:        Session,
        search_term:    str | None = None,
        emitter_id:     UUID | None = None,
        receiver_id:    UUID | None = None,
        start_date:     date | None = None,
        end_date:       date | None = None,
        skip:           int = 0,
        limit:          int = 20,
        sort_by:        str = "invoice_date",
        sort_order:     str = "desc",
    ) -> tuple[list[InvoiceModel], int]:
        """Search all invoices, including those without an associated document."""

        statement = select(InvoiceModel)

        # Search the invoice number and optional general description.
        search_term = (search_term or "").strip()
        if search_term:
            escaped_term = search_term.replace("/", "//").replace("%", "/%").replace("_", "/_")
            pattern = f"%{escaped_term}%"

            statement = statement.where(or_(
                    InvoiceModel.invoice_number.ilike(pattern, escape="/"),
                    InvoiceModel.description.ilike(pattern, escape="/")))

        # Apply exact company filters.
        if emitter_id is not None:
            statement = statement.where(InvoiceModel.emitter_id == emitter_id)
        if receiver_id is not None:
            statement = statement.where(InvoiceModel.receiver_id == receiver_id)
        # Invoice dates are DATE values; both boundaries are inclusive.
        if start_date is not None:
            statement = statement.where(InvoiceModel.invoice_date >= start_date)
        if end_date is not None:
            statement = statement.where(InvoiceModel.invoice_date <= end_date)

        # Count all matching invoices before applying pagination.
        count_statement = select(func.count()).select_from(statement.subquery())
        total 			= session.exec(count_statement).one()

        # Restrict sorting to explicitly supported columns.
        sort_columns = {
            "invoice_number":   InvoiceModel.invoice_number,
            "invoice_date":     InvoiceModel.invoice_date,
            "total":            InvoiceModel.total,
            "created_at":       InvoiceModel.created_at,
            "updated_at":       InvoiceModel.updated_at,
        }

        if sort_by not in sort_columns:
            raise ValueError(f"Unsupported invoice sort field: {sort_by}")
        if sort_order not in ("asc", "desc"):
            raise ValueError("sort_order must be asc or desc.")

        column  = sort_columns[sort_by]
        order   = column.asc() if sort_order == "asc" else column.desc()

        # Use the ID as a stable tie-breaker and load the page's lines.
        statement = (statement.options(selectinload(InvoiceModel.lines))
            .order_by(order, InvoiceModel.invoice_id)
            .offset(skip)
            .limit(limit))
        invoice_models = list(session.exec(statement).all())
        return (invoice_models, total)

    # CREATION

    @staticmethod
    def create(
        session:                    Session,
        emitter_id:                 UUID,
        receiver_id:                UUID,
        
        invoice_number:             str,
        invoice_date:               date,        
        operation_date:             date | None = None,
        expiration_date:            date | None = None,

        document_id:                UUID | None = None,
        description:                str | None = None,
        
        invoice_base_amount:        Decimal = Decimal("0.00"),
        vat_percentage:             Decimal = Decimal("21.00"),
        vat_amount:                 Decimal = Decimal("0.00"),
        total:                      Decimal = Decimal("0.00"),       
        
        purchase_order_reference:   str | None = None,
        delivery_note_references:   Sequence[str] = (),
        lines:                      Sequence[InvoiceLine | dict[str, Any]] = (),
    ) -> InvoiceModel:
        """Create an invoice and its ordered lines without committing."""

        line_models = InvoiceRepository._build_line_models(lines)

        new_invoice = InvoiceModel(
            document_id                 = document_id,
            emitter_id                  = emitter_id,
            receiver_id                 = receiver_id,
            invoice_number              = normalize_document_text(invoice_number),
            description                 = description,
            invoice_date                = invoice_date,
            operation_date              = operation_date,
            expiration_date             = expiration_date,
            invoice_base_amount         = invoice_base_amount,
            vat_percentage              = vat_percentage,
            vat_amount                  = vat_amount,
            total                       = total,
            purchase_order_reference    = purchase_order_reference,
            delivery_note_references    = list(delivery_note_references),
        )

        # The relationship assigns invoice_id to each line during flush.
        new_invoice.lines = line_models

        session.add(new_invoice)
        session.flush()
        return new_invoice

    # UPDATE

    @staticmethod
    def update(session: Session, invoice: InvoiceModel, update_data: dict[str, Any]) -> InvoiceModel:
        """Update permitted fields and replace supplied detail lines completely."""

        allowed_fields = {
            "emitter_id",
            "receiver_id",
            "invoice_number",
            "description",
            "invoice_date",
            "operation_date",
            "expiration_date",
            "invoice_base_amount",
            "vat_percentage",
            "vat_amount",
            "total",
            "purchase_order_reference",
            "delivery_note_references",
            "lines",
        }

        invalid_fields = set(update_data) - allowed_fields
        if invalid_fields:
            raise ValueError(f"Fields not allowed in update(): {', '.join(sorted(invalid_fields))}")

        invoice_data    = update_data.copy()
        replace_lines   = "lines" in invoice_data
        new_lines: tuple[InvoiceLine, ...] = ()
        lines_changed   = False

        # Validate and compare line values without considering internal IDs.
        if replace_lines:
            supplied_lines = invoice_data.pop("lines")
            new_lines = tuple(InvoiceLine.model_validate(line) for line in supplied_lines)
            current_lines = tuple(InvoiceLine.model_validate(line_model) for line_model in invoice.lines)
            lines_changed = new_lines != current_lines

        if "invoice_number" in invoice_data:
            invoice_data["invoice_number"] = normalize_document_text(invoice_data["invoice_number"])

        # Assign a new list so SQLAlchemy detects array replacements.
        if "delivery_note_references" in invoice_data:
            invoice_data["delivery_note_references"] = list(invoice_data["delivery_note_references"])

        fields_changed = any(getattr(invoice, field) != value for field, value in invoice_data.items())

        if not fields_changed and not lines_changed:
            return invoice

        if lines_changed:
            # Delete old positions before inserting their replacements.
            invoice.lines.clear()
            session.flush()
            invoice.lines.extend(InvoiceRepository._build_line_models(new_lines))

        for field, value in invoice_data.items():
            setattr(invoice, field, value)

        invoice.updated_at = datetime.now(timezone.utc)

        session.flush()
        return invoice

    # DELETION

    @staticmethod
    def delete(session: Session, invoice: InvoiceModel) -> None:
        """Delete an invoice and its dependent lines without committing."""

        session.delete(invoice)
        session.flush()

    # INTERNAL LINE MAPPING

    @staticmethod
    def _build_line_models(lines: Sequence[InvoiceLine | dict[str, Any]]) -> list[InvoiceLineModel]:
        """Convert domain lines or dictionaries into ordered persistence models."""

        line_models = []

        for position, line_data in enumerate(lines, start=1):
            line = InvoiceLine.model_validate(line_data)

            line_model = InvoiceLineModel(
                line_number     = position,
                description     = line.description,
                quantity        = line.quantity,
                unit_price      = line.unit_price,
                discount_amount = line.discount_amount,
                total           = line.total,
            )
            line_models.append(line_model)
        return line_models

    # EXISTING EXPORT QUERY

    @staticmethod
    def get_invoices_complete(
        session:    Session,
        start_date: date | None = None,
        end_date:   date | None = None,
        cif:        str | None = None,
    ) -> Sequence[Row[tuple[InvoiceModel, CompanyModel, DocumentModel | None]]]:
        """Retrieve invoices with their issuer and associated document."""

        statement = (select(InvoiceModel, CompanyModel, DocumentModel)
            .join(CompanyModel, InvoiceModel.emitter_id == CompanyModel.company_id)
            .outerjoin(DocumentModel, InvoiceModel.document_id == DocumentModel.document_id)
            .options(selectinload(InvoiceModel.lines)))

        if start_date is not None:
            statement = statement.where(InvoiceModel.invoice_date >= start_date)
        if end_date is not None:
            statement = statement.where(InvoiceModel.invoice_date <= end_date)
        if cif:
            statement = statement.where(CompanyModel.cif == cif)
            
        statement = statement.order_by(InvoiceModel.invoice_date.desc(), InvoiceModel.invoice_id)

        invoices_list = session.exec(statement).all()
        return invoices_list