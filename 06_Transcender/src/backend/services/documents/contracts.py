"""Request and response contracts for document management."""

import json 
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, TypedDict, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from domain.enums import DocumentType, ProcessStatus
from domain.document import normalize_document_text
from domain.invoice import InvoiceLine, INVOICE_DESCRIPTION_MAX_LENGTH, INVOICE_REFERENCE_MAX_LENGTH,    normalize_delivery_references

# SEARCH OPTIONS
# Fields available for sorting document search results.
DocumentSortField = Literal["received_at", "filename", "document_type", "status"]


# RESPONSE CONTRACTS

class DocumentResponse(BaseModel):
    """Public document metadata returned in searches and personal data exports."""

    model_config = ConfigDict(extra="forbid")

    document_id:	UUID	    # Identifier of the registered document.    
    filename:		str
    reference:		str | None	# Invoice number or delivery note reference.

    mime_type:		str
    size_bytes:		int = Field(ge=0)
    
    document_type:	DocumentType
    status:			ProcessStatus
    
    received_at:	datetime
    updated_at:		datetime
    

class DocumentListResponse(BaseModel):
    """Paginated document search results."""

    model_config = ConfigDict(extra="forbid")

    items:	list[DocumentResponse]
    total:	int
    skip:	int
    limit:	int


# REQUEST CONTRACTS

class DocumentSaveBase(BaseModel):
    """Define common confirmed document data submitted for persistence."""

    model_config = ConfigDict(extra="forbid")

    # Business reference, not the registered document UUID.
    document_id: str = Field(min_length=1, max_length=100)

    emitter_cif:    str = Field(min_length=1, max_length=30)
    emitter_name:   str = Field(min_length=1, max_length=255)

    receiver_cif:   str = Field(min_length=1, max_length=30)
    receiver_name:  str = Field(min_length=1, max_length=255)

    document_date: 	date

    document_base_amount:   Decimal = Field(default=Decimal("0.00"), ge=0)
    vat_percentage:         Decimal = Field(default=Decimal("21.00"), ge=0, le=100)
    vat_amount:             Decimal = Field(default=Decimal("0.00"), ge=0)
    total:                  Decimal = Field(ge=0)


class InvoiceSavePayload(DocumentSaveBase):
    """Define confirmed invoice data, including its detail lines."""

    document_type: Literal[DocumentType.INVOICE]

    description: str | None = Field(..., min_length=1, max_length=INVOICE_DESCRIPTION_MAX_LENGTH)

    operation_date:     date | None = Field(...)
    expiration_date:    date | None = Field(...)

    purchase_order_reference: str | None = Field(..., min_length=1, max_length=INVOICE_REFERENCE_MAX_LENGTH)

    delivery_note_references: tuple[str, ...] = Field(...)
    lines: tuple[InvoiceLine, ...] = Field(...)

    @field_validator("description", "purchase_order_reference", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        """Normalize supplied optional invoice text."""
        if value is None:
            return None
        return normalize_document_text(value)

    @field_validator("delivery_note_references")
    @classmethod
    def normalize_delivery_note_references(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        """Normalize delivery references while preserving their order."""
        return normalize_delivery_references(values)


class DeliveryNoteSavePayload(DocumentSaveBase):
    """Define confirmed delivery note data submitted for persistence."""

    document_type: Literal[DocumentType.DELIVERY_NOTE]


# INTERNAL CONTRACTS

class ValidatedDocument(BaseModel):
    """Describe a validated temporary file ready for encrypted storage."""

    model_config = ConfigDict(extra="forbid")

    temp_path:			str
    file_id:			str
    unique_filename:	str
    file_mime:			str
    size_bytes:			int


# IMPORT CONTRACTS

class InvoiceImport(BaseModel):
    """Describe one invoice submitted through a structured import."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    invoice_number:	    str = Field(min_length=1, max_length=100)
    description: 	    str | None = Field(default=None, min_length=1, max_length=INVOICE_DESCRIPTION_MAX_LENGTH)

    invoice_date:		date
    operation_date:     date | None = None
    expiration_date:	date | None = None

    emitter_cif:	    str = Field(min_length=1, max_length=30)
    receiver_cif:	    str = Field(min_length=1, max_length=30)

    invoice_base_amount:	Decimal = Field(ge=0, max_digits=12, decimal_places=2, allow_inf_nan=False)
    vat_percentage:			Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    vat_amount:				Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    total:					Decimal = Field(ge=0, max_digits=12, decimal_places=2)

    purchase_order_reference:   str | None = Field(default=None, min_length=1, max_length=INVOICE_REFERENCE_MAX_LENGTH)
    delivery_note_references:   tuple[str, ...] = ()
    lines:                      tuple[InvoiceLine, ...] = ()

    @field_validator("emitter_cif", "receiver_cif")
    @classmethod
    def validate_cif(cls, value: str) -> str:
        """Reject empty company identifiers and normalize their case."""
        if not value:
            raise ValueError("CIF cannot be empty")
        return value.upper()

    @field_validator("invoice_number")
    @classmethod
    def validate_invoice_number(cls, value: str) -> str:
        """Require a nonblank invoice number and remove surrounding whitespace."""
        if not value.strip():
            raise ValueError("Invoice number cannot be empty.")
        return value.strip()

    # Apply blank-date normalization to both optional dates.
    @field_validator("operation_date", "expiration_date", mode="before")
    @classmethod
    def normalize_optional_date(cls, value: object) -> object:
        """Treat a blank optional date as an absent value."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("description", "purchase_order_reference", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        """Normalize optional text and accept empty import cells as absent values."""
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return normalize_document_text(value)

    @field_validator("delivery_note_references", "lines", mode="before")
    @classmethod
    def parse_collection(cls, value: Any) -> Any:
        """Decode JSON collections stored in CSV cells or flat XML fields."""

        # Native JSON arrays are validated directly by Pydantic.
        if not isinstance(value, str):
            return value
        if not value.strip():
            return ()
        try:
            parsed_value = json.loads(value, parse_float=Decimal)
        except (json.JSONDecodeError, RecursionError) as error:
            raise ValueError("The field must contain a valid JSON array.") from error

        if not isinstance(parsed_value, list):
            raise ValueError("The field must contain a JSON array.")
        return parsed_value

    @field_validator("delivery_note_references")
    @classmethod
    def normalize_delivery_note_references(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        """Normalize delivery references while preserving their order."""
        return normalize_delivery_references(values)


class DeliveryNoteImport(BaseModel):
    """Describe one delivery note submitted through a structured import."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    delivery_reference_number: str = Field(min_length=1, max_length=100)

    delivery_date:  date

    supplier_cif:	str = Field(min_length=1, max_length=30)
    receiver_cif:	str = Field(min_length=1, max_length=30)

    delivery_base_amount:	Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    vat_percentage:			Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    vat_amount:				Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    total:					Decimal = Field(ge=0, max_digits=12, decimal_places=2)

    @field_validator("supplier_cif", "receiver_cif")
    @classmethod
    def normalize_cif(cls, value: str) -> str:
        """Normalize company identifiers and reject empty values."""
        value = value.strip().upper()
        if not value:
            raise ValueError("CIF cannot be empty.")
        return value

    @field_validator("delivery_reference_number")
    @classmethod
    def validate_reference_number(cls, value: str) -> str:
        """Require a nonblank delivery reference and remove surrounding whitespace."""
        if not value.strip():
            raise ValueError("Delivery reference number cannot be empty.")
        return value.strip()


# INTERNAL IMPORT CONTRACTS

ImportRecord = InvoiceImport | DeliveryNoteImport
ValidatedRecord = tuple[int, ImportRecord]


class FieldError(TypedDict):
    """Describe one validation failure associated with a record field."""
    field:		str
    code:		str
    message:	str


class RecordError(TypedDict):
    """Associate field validation failures with their original input row."""
    row:	int
    errors:	list[FieldError]
