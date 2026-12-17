"""Delivery note persistence queries and CRUD operations without transaction commits."""

from collections.abc import Sequence
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.engine import Row
from sqlmodel import Session, select

from domain.document import normalize_document_text

from repository.db_models import DeliveryNoteModel, CompanyModel, DocumentModel


class DeliveryNoteRepository:
    """Read and persist delivery notes without committing transactions."""

    # LOOKUPS

    @staticmethod
    def get_by_id(session: Session, delivery_id: UUID) -> DeliveryNoteModel | None:
        """Find a delivery note by its identifier."""
        delivery_note_model = session.get(DeliveryNoteModel, delivery_id)
        return delivery_note_model

    @staticmethod
    def get_by_id_for_update(session: Session, delivery_id: UUID) -> DeliveryNoteModel | None:
        """Lock and refresh a delivery note before modification."""
        statement = (select(DeliveryNoteModel).where(DeliveryNoteModel.delivery_id == delivery_id)
            .with_for_update()
            .execution_options(populate_existing=True))
        delivery_note_model = session.exec(statement).first()
        return delivery_note_model

    @staticmethod
    def get_by_supplier_and_reference(session: Session, supplier_id: UUID, delivery_reference_number: str) -> DeliveryNoteModel | None:
        """Find a delivery note by its supplier and business reference."""
        statement = select(DeliveryNoteModel).where(
            DeliveryNoteModel.supplier_id == supplier_id,
            DeliveryNoteModel.delivery_reference_number == delivery_reference_number)
        delivery_note_model = session.exec(statement).first()
        return delivery_note_model

    # SEARCH

    @staticmethod
    def search(
        session:        Session,
        search_term:    str | None = None,
        supplier_id:    UUID | None = None,
        receiver_id:    UUID | None = None,
        start_date:     date | None = None,
        end_date:       date | None = None,
        skip:           int = 0,
        limit:          int = 20,
        sort_by:        str = "delivery_date",
        sort_order:     str = "desc",
    ) -> tuple[list[DeliveryNoteModel], int]:
        """Search all delivery notes, including those without an associated document."""

        statement = select(DeliveryNoteModel)

        # Search the business reference using literal user input.
        search_term = (search_term or "").strip()
        if search_term:
            escaped_term = search_term.replace("/", "//").replace("%", "/%").replace("_", "/_")
            pattern = f"%{escaped_term}%"

            statement = statement.where(DeliveryNoteModel.delivery_reference_number.ilike(pattern, escape="/"))

        # Apply exact company filters.
        if supplier_id is not None:
            statement = statement.where(DeliveryNoteModel.supplier_id == supplier_id)
        if receiver_id is not None:
            statement = statement.where(DeliveryNoteModel.receiver_id == receiver_id)
        # Delivery dates are DATE values; both boundaries are inclusive.
        if start_date is not None:
            statement = statement.where(DeliveryNoteModel.delivery_date >= start_date)
        if end_date is not None:
            statement = statement.where(DeliveryNoteModel.delivery_date <= end_date)

        # Count matching records before applying pagination.
        count_statement = select(func.count()).select_from(statement.subquery())
        total           = session.exec(count_statement).one()

        # Restrict sorting to explicitly supported columns.
        sort_columns = {
            "delivery_reference_number":    DeliveryNoteModel.delivery_reference_number,
            "delivery_date":                DeliveryNoteModel.delivery_date,
            "total":                        DeliveryNoteModel.total,
            "created_at":                   DeliveryNoteModel.created_at,
            "updated_at":                   DeliveryNoteModel.updated_at,
        }

        if sort_by not in sort_columns:
            raise ValueError(f"Unsupported delivery note sort field: {sort_by}")
        if sort_order not in ("asc", "desc"):
            raise ValueError("sort_order must be asc or desc.")

        column  = sort_columns[sort_by]
        order   = column.asc() if sort_order == "asc" else column.desc()

        # Use the identifier as a stable tie-breaker.
        statement = (statement
            .order_by(order, DeliveryNoteModel.delivery_id)
            .offset(skip)
            .limit(limit))
        delivery_notes_models = list(session.exec(statement).all())
        return (delivery_notes_models, total)

    # CREATION

    @staticmethod
    def create(
        session:                    Session,
        supplier_id:                UUID,
        receiver_id:                UUID,
        delivery_reference_number:  str,
        delivery_date:              date,
        document_id:                UUID | None = None,
        delivery_base_amount:       Decimal = Decimal("0.00"),
        vat_percentage:             Decimal = Decimal("21.00"),
        vat_amount:                 Decimal = Decimal("0.00"),
        total:                      Decimal = Decimal("0.00"),
    ) -> DeliveryNoteModel:
        """Create and flush a delivery note without committing."""

        new_delivery_note = DeliveryNoteModel(
            document_id                 = document_id,
            supplier_id                 = supplier_id,
            receiver_id                 = receiver_id,
            delivery_reference_number   = normalize_document_text(delivery_reference_number),
            delivery_date               = delivery_date,
            delivery_base_amount        = delivery_base_amount,
            vat_percentage              = vat_percentage,
            vat_amount                  = vat_amount,
            total                       = total )

        session.add(new_delivery_note)
        session.flush()
        return new_delivery_note

    # UPDATE

    @staticmethod
    def update(session: Session, delivery_note: DeliveryNoteModel, update_data: dict[str, Any]) -> DeliveryNoteModel:
        """Update permitted delivery note fields without committing."""

        allowed_fields = {
            "supplier_id",
            "receiver_id",
            "delivery_reference_number",
            "delivery_date",
            "delivery_base_amount",
            "vat_percentage",
            "vat_amount",
            "total" }

        invalid_fields = set(update_data) - allowed_fields
        if invalid_fields:
            raise ValueError(f"Fields not allowed in update(): {', '.join(sorted(invalid_fields))}")

        delivery_data = update_data.copy()
        if "delivery_reference_number" in delivery_data:
            delivery_data["delivery_reference_number"] = normalize_document_text(delivery_data["delivery_reference_number"])

        fields_changed = any(getattr(delivery_note, field) != value for field, value in delivery_data.items())

        if not fields_changed:
            return delivery_note

        for field, value in delivery_data.items():
            setattr(delivery_note, field, value)

        delivery_note.updated_at = datetime.now(timezone.utc)

        session.flush()
        return delivery_note

    # DELETION

    @staticmethod
    def delete(session: Session, delivery_note: DeliveryNoteModel) -> None:
        """Delete a delivery note without deleting its associated document."""

        session.delete(delivery_note)
        session.flush()

    # EXPORT QUERY

    @staticmethod
    def get_delivery_notes_complete(
        session:    Session,
        start_date: date | None = None,
        end_date:   date | None = None,
        cif:        str | None = None,
    ) -> Sequence[Row[tuple[DeliveryNoteModel, CompanyModel, DocumentModel | None]]]:
        """Retrieve delivery notes with their supplier and optional document."""

        statement = (select(DeliveryNoteModel, CompanyModel, DocumentModel)
            .join(CompanyModel, DeliveryNoteModel.supplier_id == CompanyModel.company_id)
            .outerjoin(DocumentModel, DeliveryNoteModel.document_id == DocumentModel.document_id))

        if start_date is not None:
            statement = statement.where(DeliveryNoteModel.delivery_date >= start_date)
        if end_date is not None:
            statement = statement.where(DeliveryNoteModel.delivery_date <= end_date)
        if cif:
            statement = statement.where(CompanyModel.cif == cif)

        statement = statement.order_by(DeliveryNoteModel.delivery_date.desc(), DeliveryNoteModel.delivery_id)
        delivery_notes_list = session.exec(statement).all()
        
        return delivery_notes_list