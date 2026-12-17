"""Request and response contracts for delivery note management."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from domain.document import normalize_document_text
from domain.delivery_note import (
    DELIVERY_REFERENCE_MAX_LENGTH,
    DELIVERY_AMOUNT_MAX_DIGITS,
    DELIVERY_AMOUNT_DECIMAL_PLACES,
    DELIVERY_VAT_PERCENTAGE_MAX_DIGITS,
    DELIVERY_VAT_PERCENTAGE_DECIMAL_PLACES )


# SEARCH OPTIONS

DeliveryNoteSortField = Literal[ "delivery_reference_number", "delivery_date", "total", "created_at", "updated_at" ]


# RESPONSE CONTRACTS

class DeliveryNoteResponse(BaseModel):
    """Public delivery note representation."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    # IDENTIFICATION AND RELATIONS
    delivery_id: UUID
    document_id: UUID | None = None

    supplier_id: UUID
    receiver_id: UUID

    # BUSINESS REFERENCE
    delivery_reference_number: str

    # BUSINESS DATE
    delivery_date: date

    # FINANCIAL TOTALS
    delivery_base_amount: Decimal
    vat_percentage:       Decimal
    vat_amount:           Decimal
    total:                Decimal

    # PERSISTENCE TIMESTAMPS
    created_at: datetime
    updated_at: datetime


class DeliveryNoteListResponse(BaseModel):
    """Paginated delivery note search results."""

    model_config = ConfigDict(extra="forbid")
    items: list[DeliveryNoteResponse]
    total: int = Field(ge=0)
    skip:  int = Field(ge=0)
    limit: int = Field(gt=0)


# REQUEST CONTRACTS

class CreateDeliveryNoteRequest(BaseModel):
    """Editable data required to create a delivery note without an associated file."""

    model_config = ConfigDict(extra="forbid")

    # COMPANY RELATIONS
    supplier_id: UUID
    receiver_id: UUID

    # BUSINESS REFERENCE
    delivery_reference_number: str = Field(min_length=1, max_length=DELIVERY_REFERENCE_MAX_LENGTH)

    # BUSINESS DATE
    delivery_date: date

    # FINANCIAL TOTALS
    delivery_base_amount: Decimal = Field(
        ge              = 0,
        max_digits      = DELIVERY_AMOUNT_MAX_DIGITS,
        decimal_places  = DELIVERY_AMOUNT_DECIMAL_PLACES,
        allow_inf_nan   = False)

    vat_percentage: Decimal = Field(
        ge              = 0,
        le              = 100,
        max_digits      = DELIVERY_VAT_PERCENTAGE_MAX_DIGITS,
        decimal_places  = DELIVERY_VAT_PERCENTAGE_DECIMAL_PLACES,
        allow_inf_nan   = False)

    vat_amount: Decimal = Field(
        ge              = 0,
        max_digits      = DELIVERY_AMOUNT_MAX_DIGITS,
        decimal_places  = DELIVERY_AMOUNT_DECIMAL_PLACES,
        allow_inf_nan   = False)

    total: Decimal = Field(
        ge              = 0,
        max_digits      = DELIVERY_AMOUNT_MAX_DIGITS,
        decimal_places  = DELIVERY_AMOUNT_DECIMAL_PLACES,
        allow_inf_nan   = False)

    # FIELD NORMALIZATION

    @field_validator("delivery_reference_number", mode="before")
    @classmethod
    def normalize_delivery_reference_number(cls, value: str) -> str:
        """Trim the delivery reference and reject non-string or blank values."""
        return normalize_document_text(value)


class ReplaceDeliveryNoteRequest(CreateDeliveryNoteRequest):
    """Complete editable representation used to replace an existing delivery note."""