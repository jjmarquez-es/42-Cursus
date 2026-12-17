"""Request and response contracts for invoice management."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from domain.document import normalize_document_text
from domain.invoice import (
    InvoiceLine,
    INVOICE_NUMBER_MAX_LENGTH,
    INVOICE_REFERENCE_MAX_LENGTH,
    INVOICE_DESCRIPTION_MAX_LENGTH,
    INVOICE_AMOUNT_MAX_DIGITS,
    INVOICE_AMOUNT_DECIMAL_PLACES,
    INVOICE_VAT_PERCENTAGE_MAX_DIGITS,
    INVOICE_VAT_PERCENTAGE_DECIMAL_PLACES,
    normalize_delivery_references,
)

# SEARCH OPTIONS

InvoiceSortField = Literal["invoice_number", "invoice_date", "total", "created_at", "updated_at"]


# RESPONSE CONTRACTS

class InvoiceResponse(BaseModel):
    """Public invoice representation, including its detail lines."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    # IDENTIFICATION AND RELATIONS

    invoice_id: 	UUID
    document_id: 	UUID | None = None

    emitter_id: 	UUID
    receiver_id: 	UUID

    # BUSINESS REFERENCE

    invoice_number: str
    description: 	str | None = None

    # BUSINESS DATES

    invoice_date: 		date
    operation_date:		date | None = None
    expiration_date: 	date | None = None

    # FINANCIAL TOTALS

    invoice_base_amount: 	Decimal
    vat_percentage:			Decimal
    vat_amount: 			Decimal
    total: 					Decimal

    # DETAIL LINES AND RELATED REFERENCES

    lines: tuple[InvoiceLine, ...] = ()

    purchase_order_reference: str | None = None
    delivery_note_references: tuple[str, ...] = ()

    # PERSISTENCE TIMESTAMPS

    created_at: datetime
    updated_at: datetime


class InvoiceListResponse(BaseModel):
    """Paginated invoice search results."""

    model_config = ConfigDict(extra="forbid")
    items: 	list[InvoiceResponse]
    total: 	int = Field(ge=0)
    skip: 	int = Field(ge=0)
    limit: 	int = Field(gt=0)


# REQUEST CONTRACTS

class CreateInvoiceRequest(BaseModel):
    """Editable data required to create an invoice without an associated file."""

    model_config = ConfigDict(extra="forbid")

    # COMPANY RELATIONS

    emitter_id: 	UUID
    receiver_id: 	UUID

    # BUSINESS REFERENCE

    invoice_number: str = Field(min_length=1, max_length=INVOICE_NUMBER_MAX_LENGTH)

    description: str | None = Field(default=None, min_length=1, max_length=INVOICE_DESCRIPTION_MAX_LENGTH)

    # BUSINESS DATES

    invoice_date: 		date
    operation_date: 	date | None = None
    expiration_date: 	date | None = None

    # FINANCIAL TOTALS

    invoice_base_amount: Decimal = Field(
        ge				= 0,
        max_digits		= INVOICE_AMOUNT_MAX_DIGITS,
        decimal_places	= INVOICE_AMOUNT_DECIMAL_PLACES,
        allow_inf_nan	= False)

    vat_percentage: Decimal = Field(
        ge				= 0,
        le				= 100,
        max_digits		= INVOICE_VAT_PERCENTAGE_MAX_DIGITS,
        decimal_places	= INVOICE_VAT_PERCENTAGE_DECIMAL_PLACES,
        allow_inf_nan	= False)

    vat_amount: Decimal = Field(
        ge				= 0,
        max_digits		= INVOICE_AMOUNT_MAX_DIGITS,
        decimal_places	= INVOICE_AMOUNT_DECIMAL_PLACES,
        allow_inf_nan	= False)

    total: Decimal = Field(
        ge				= 0,
        max_digits		= INVOICE_AMOUNT_MAX_DIGITS,
        decimal_places	= INVOICE_AMOUNT_DECIMAL_PLACES,
        allow_inf_nan	= False)

    # DETAIL LINES AND RELATED REFERENCES

    lines: tuple[InvoiceLine, ...] = ()
    purchase_order_reference: str | None = Field(default=None, min_length=1, max_length=INVOICE_REFERENCE_MAX_LENGTH)
    delivery_note_references: tuple[str, ...] = ()

    # FIELD NORMALIZATION

    @field_validator("invoice_number", mode="before")
    @classmethod
    def normalize_invoice_number(cls, value: str) -> str:
        """Normalize the invoice reference without changing its case."""
        return normalize_document_text(value)

    @field_validator("description", "purchase_order_reference", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        """Normalize supplied optional text."""
        if value is None:
            return None
        return normalize_document_text(value)

    @field_validator("delivery_note_references")
    @classmethod
    def normalize_delivery_note_references(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        """Normalize delivery references while preserving their order."""
        return normalize_delivery_references(values)


class ReplaceInvoiceRequest(CreateInvoiceRequest):
    """Complete editable representation used to replace an existing invoice."""

    # Override creation defaults so PUT requires every editable field.
    # Nullable fields must be explicitly supplied, even when their value is null.

    description: 		str | None = Field(..., min_length=1, max_length=INVOICE_DESCRIPTION_MAX_LENGTH)

    operation_date: 	date | None = Field(...)
    expiration_date: 	date | None = Field(...)

    lines: tuple[InvoiceLine, ...] = Field(...)
    purchase_order_reference: str | None = Field(..., min_length=1, max_length=INVOICE_REFERENCE_MAX_LENGTH)
    delivery_note_references: tuple[str, ...] = Field(...)