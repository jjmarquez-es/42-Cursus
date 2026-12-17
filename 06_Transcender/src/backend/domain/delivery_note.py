"""Define delivery note domain data for single-rate VAT delivery notes."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from domain.document import normalize_document_text


# DOMAIN CONSTANTS

DELIVERY_REFERENCE_MAX_LENGTH: 		int = 100

DELIVERY_AMOUNT_MAX_DIGITS:      	int = 12
DELIVERY_AMOUNT_DECIMAL_PLACES:  	int = 2

DELIVERY_VAT_PERCENTAGE_MAX_DIGITS:      int = 5
DELIVERY_VAT_PERCENTAGE_DECIMAL_PLACES:  int = 2


# DELIVERY NOTE DOMAIN MODEL

class DeliveryNote(BaseModel):
    """Represent a euro-denominated delivery note with one applied VAT rate."""

    model_config = ConfigDict(extra="forbid", frozen=True, from_attributes=True)

    # IDENTIFICATION AND RELATIONS
    delivery_id: UUID
    document_id: UUID | None = None

    supplier_id: UUID
    receiver_id: UUID

    # BUSINESS REFERENCE
    delivery_reference_number: str = Field(min_length=1, max_length=DELIVERY_REFERENCE_MAX_LENGTH)

    # BUSINESS DATE
    delivery_date: date

    # FINANCIAL TOTALS
    # All monetary amounts are expressed in euros.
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

    # PERSISTENCE TIMESTAMPS
    created_at: datetime
    updated_at: datetime

    # FIELD NORMALIZATION

    @field_validator("delivery_reference_number", mode="before")
    @classmethod
    def normalize_delivery_reference_number(cls, value: str) -> str:
        """Trim the delivery reference and reject non-string or blank values."""

        return normalize_document_text(value)


# Business rules enforced by application services and persistence:
# - The supplying and receiving companies must exist.
# - A supplier cannot have two delivery notes with the same reference.
# - Associated documents must remain consistent with delivery note operations.
# - Changes require the appropriate permissions.