"""Define invoice domain data and detail lines for single-rate VAT invoices."""

from typing import Annotated
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from domain.document import normalize_document_text


# DOMAIN CONSTANTS

INVOICE_NUMBER_MAX_LENGTH: 		int = 100
INVOICE_REFERENCE_MAX_LENGTH: 	int = 100
INVOICE_DESCRIPTION_MAX_LENGTH: int = 1000

INVOICE_AMOUNT_MAX_DIGITS: 		int = 12
INVOICE_AMOUNT_DECIMAL_PLACES: 	int = 2

INVOICE_QUANTITY_MAX_DIGITS: 		int = 12
INVOICE_QUANTITY_DECIMAL_PLACES: 	int = 4

INVOICE_VAT_PERCENTAGE_MAX_DIGITS: 		int = 5
INVOICE_VAT_PERCENTAGE_DECIMAL_PLACES: 	int = 2

def normalize_delivery_references(values: tuple[str, ...]) -> tuple[str, ...]:
    """Normalize delivery references while preserving their order."""

    references = []

    for value in values:
        reference = normalize_document_text(value)
        if len(reference) > INVOICE_REFERENCE_MAX_LENGTH:
            raise ValueError(f"Delivery note references cannot exceed {INVOICE_REFERENCE_MAX_LENGTH} characters.")
        references.append(reference)
    return tuple(references)

# INVOICE DETAIL LINES

class InvoiceLine(BaseModel):
    """Represent one invoice line before VAT."""

    model_config = ConfigDict(extra="forbid", frozen=True, from_attributes=True)

    description: str = Field(min_length=1, max_length=INVOICE_DESCRIPTION_MAX_LENGTH)

    quantity: Decimal = Field(
        gt				= 0,
        max_digits		= INVOICE_QUANTITY_MAX_DIGITS,
        decimal_places	= INVOICE_QUANTITY_DECIMAL_PLACES,
        allow_inf_nan	= False)

    # Unit price before VAT.
    unit_price: Decimal = Field(
        ge				= 0,
        max_digits		= INVOICE_AMOUNT_MAX_DIGITS,
        decimal_places	= INVOICE_AMOUNT_DECIMAL_PLACES,
        allow_inf_nan	= False)

    # Discount applied to the complete line, when explicitly indicated.
    discount_amount: Annotated[Decimal, Field(
        ge				= 0,
        max_digits		= INVOICE_AMOUNT_MAX_DIGITS,
        decimal_places	= INVOICE_AMOUNT_DECIMAL_PLACES,
        allow_inf_nan	= False,
    )] | None = None

    # Net line amount after discounts and before VAT.
    total: Decimal = Field(
        ge				= 0,
        max_digits		= INVOICE_AMOUNT_MAX_DIGITS,
        decimal_places	= INVOICE_AMOUNT_DECIMAL_PLACES,
        allow_inf_nan	= False)

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value: str) -> str:
        """Require a nonblank description."""
        return normalize_document_text(value)


# INVOICE DOMAIN MODEL

class Invoice(BaseModel):
    """Represent a euro-denominated invoice with one applied VAT rate."""

    model_config = ConfigDict(extra="forbid", frozen=True, from_attributes=True)

    # IDENTIFICATION AND RELATIONS

    invoice_id: 	UUID
    document_id: 	UUID | None = None

    emitter_id: 	UUID
    receiver_id: 	UUID

    # BUSINESS REFERENCE

    invoice_number: str = Field(min_length=1, max_length=INVOICE_NUMBER_MAX_LENGTH)
    description: 	str | None = Field(default=None, min_length=1, max_length=INVOICE_DESCRIPTION_MAX_LENGTH)

    # BUSINESS DATES

    invoice_date: 		date
    operation_date: 	date | None = None
    expiration_date: 	date | None = None

    # FINANCIAL TOTALS
    # All monetary amounts are expressed in euros.

    invoice_base_amount: Decimal = Field(
        ge				= 0,
        max_digits		= INVOICE_AMOUNT_MAX_DIGITS,
        decimal_places	= INVOICE_AMOUNT_DECIMAL_PLACES,
        allow_inf_nan	= False,
    )

    vat_percentage: Decimal = Field(
        ge				= 0,
        le				=100,
        max_digits		= INVOICE_VAT_PERCENTAGE_MAX_DIGITS,
        decimal_places	= INVOICE_VAT_PERCENTAGE_DECIMAL_PLACES,
        allow_inf_nan	= False,
    )

    vat_amount: Decimal = Field(
        ge				= 0,
        max_digits		= INVOICE_AMOUNT_MAX_DIGITS,
        decimal_places	= INVOICE_AMOUNT_DECIMAL_PLACES,
        allow_inf_nan	= False,
    )

    total: Decimal = Field(
        ge				= 0,
        max_digits		= INVOICE_AMOUNT_MAX_DIGITS,
        decimal_places	= INVOICE_AMOUNT_DECIMAL_PLACES,
        allow_inf_nan	= False,
    )

    # DETAIL LINES

    lines: tuple[InvoiceLine, ...] = ()

    # RELATED BUSINESS REFERENCES

    purchase_order_reference: str | None = Field(default = None, min_length	= 1, max_length	= INVOICE_REFERENCE_MAX_LENGTH)
    delivery_note_references: tuple[str, ...] = ()

    # PERSISTENCE TIMESTAMPS

    created_at: datetime
    updated_at: datetime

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
        return normalize_delivery_references(values)


# Business rules enforced by application services and persistence:
# - The issuing and receiving companies must exist.
# - An issuer cannot have two invoices with the same invoice number.
# - Associated documents must remain consistent with invoice operations.
# - Changes require the appropriate permissions.