"""SQLModel persistence mappings for the existing PostgreSQL schema."""

from datetime import datetime, date, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Column, text, UniqueConstraint, ForeignKey, DateTime, String, Numeric, CheckConstraint
from sqlalchemy.dialects.postgresql import ARRAY
from sqlmodel import SQLModel, Field, Relationship

from domain.user import FULL_NAME_MAX_LENGTH, UserRole, ChallengePurpose
from domain.enums import CompanyType, DocumentType, ProcessStatus
from domain.invoice import ( 	INVOICE_NUMBER_MAX_LENGTH,
    							INVOICE_REFERENCE_MAX_LENGTH,
    							INVOICE_DESCRIPTION_MAX_LENGTH,
    							INVOICE_AMOUNT_MAX_DIGITS,
    							INVOICE_AMOUNT_DECIMAL_PLACES,
    							INVOICE_QUANTITY_MAX_DIGITS,
    							INVOICE_QUANTITY_DECIMAL_PLACES,
   								INVOICE_VAT_PERCENTAGE_MAX_DIGITS,
    							INVOICE_VAT_PERCENTAGE_DECIMAL_PLACES )

from domain.delivery_note import ( 	DELIVERY_REFERENCE_MAX_LENGTH,
    								DELIVERY_AMOUNT_MAX_DIGITS,
    								DELIVERY_AMOUNT_DECIMAL_PLACES,
    								DELIVERY_VAT_PERCENTAGE_MAX_DIGITS,
    								DELIVERY_VAT_PERCENTAGE_DECIMAL_PLACES )

from services.core.config import settings


def _utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


# DOCUMENT MANAGEMENT

class DocumentModel(SQLModel, table=True):
    """Persist document metadata, ownership, storage location, and processing status."""

    __tablename__ = settings.documents_tablename

    document_id: UUID | None = Field(
        default				= None,
        primary_key			= True,
        sa_column_kwargs	= {"server_default": text("gen_random_uuid()")})

    # Document owner.
    owner_id: UUID | None = Field(default = None,
        sa_column	= Column(ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True))

    filename:		str
    storage_path:	str
    mime_type:		str
    size_bytes:		int
    hash_sha256:	str = Field(unique=True)

    document_type:	DocumentType = Field(default=DocumentType.UNKNOWN)
    status:			ProcessStatus = Field(default=ProcessStatus.PENDING)

    received_at:	datetime = Field(default_factory=_utc_now)
    updated_at:		datetime = Field(default_factory=_utc_now)

class DocumentDeletionModel(SQLModel, table=True):
    """Retain the storage path until physical deletion succeeds."""

    __tablename__ = "document_deletions"
    __table_args__ = ( CheckConstraint( "attempts BETWEEN 0 AND 5", name="ck_document_deletions_attempts", ),)

    # No foreign key: this row must survive deletion of the document.
    document_id: 	UUID = Field(primary_key=True)
    storage_path: 	str
    attempts: 		int = Field(default=0, nullable=False, sa_column_kwargs={"server_default": text("0")})

    notification_email: str | None = Field(default=None, max_length=255)

    created_at: datetime = Field( default_factory=_utc_now, sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")))

class CompanyModel(SQLModel, table=True):
    """Persist company identifiers, names, and classification."""

    __tablename__ = settings.companies_tablename

    company_id: UUID | None = Field(
        default				= None,
        primary_key			= True,
        sa_column_kwargs	= {"server_default": text("gen_random_uuid()")})

    business_name:		str
    commercial_name:	str | None = None
    cif:				str = Field(unique=True)
    type:				CompanyType = Field(default=CompanyType.SUPPLIER)

    created_at:	datetime = Field(default_factory=_utc_now)
    updated_at:	datetime = Field(default_factory=_utc_now)


class InvoiceModel(SQLModel, table=True):
    """Persist invoice data and its associated detail lines."""

    __tablename__ = settings.invoices_tablename

    # Prevent duplicate invoice numbers for the same issuer.
    __table_args__ = (UniqueConstraint("emitter_id", "invoice_number", name="uq_invoice_emitter_number"),)

    # IDENTIFICATION AND RELATIONS

    invoice_id: UUID | None = Field(default = None, primary_key = True, sa_column_kwargs = {"server_default": text("gen_random_uuid()")})

    document_id: UUID | None = Field(default = None,
        sa_column   = Column(ForeignKey(f"{settings.documents_tablename}.document_id", ondelete="CASCADE"),
        unique  = True,  nullable = True))

    emitter_id: 	UUID = Field(foreign_key = f"{settings.companies_tablename}.company_id", nullable = False)
    receiver_id: 	UUID = Field(foreign_key = f"{settings.companies_tablename}.company_id", nullable = False)

    # BUSINESS REFERENCE

    invoice_number: str = Field(max_length = INVOICE_NUMBER_MAX_LENGTH, nullable = False)

    description: str | None = Field(default = None, max_length  = INVOICE_DESCRIPTION_MAX_LENGTH)

    # BUSINESS DATES

    invoice_date:       date = Field(nullable=False)
    operation_date:     date | None = None
    expiration_date:    date | None = None

    # FINANCIAL TOTALS
    # Monetary amounts are expressed in euros.

    invoice_base_amount: Decimal = Field(
        max_digits      = INVOICE_AMOUNT_MAX_DIGITS,
        decimal_places  = INVOICE_AMOUNT_DECIMAL_PLACES,
        nullable        = False)

    vat_percentage: Decimal = Field(
        max_digits      = INVOICE_VAT_PERCENTAGE_MAX_DIGITS,
        decimal_places  = INVOICE_VAT_PERCENTAGE_DECIMAL_PLACES,
        nullable        = False)

    vat_amount: Decimal = Field(
        max_digits      = INVOICE_AMOUNT_MAX_DIGITS,
        decimal_places  = INVOICE_AMOUNT_DECIMAL_PLACES,
        nullable        = False)

    total: Decimal = Field(
        max_digits      = INVOICE_AMOUNT_MAX_DIGITS,
        decimal_places  = INVOICE_AMOUNT_DECIMAL_PLACES,
        nullable        = False)

    # RELATED BUSINESS REFERENCES
    purchase_order_reference: str | None = Field(default = None, max_length  = INVOICE_REFERENCE_MAX_LENGTH)

    delivery_note_references: list[str] = Field(
        default_factory = list,
        sa_column       = Column(ARRAY(String(INVOICE_REFERENCE_MAX_LENGTH)), nullable = False, server_default  = text("'{}'")))

    # PERSISTENCE TIMESTAMPS
    created_at: datetime = Field(default_factory = _utc_now,
        sa_column = Column(DateTime(timezone=True), nullable = False, server_default = text("CURRENT_TIMESTAMP")))

    updated_at: datetime = Field(default_factory = _utc_now,
        sa_column = Column(DateTime(timezone=True), nullable = False, server_default = text("CURRENT_TIMESTAMP")))

    # DETAIL LINES
    lines: list["InvoiceLineModel"] = Relationship(
        back_populates          = "invoice",
        sa_relationship_kwargs  = {
            "cascade":          "all, delete-orphan",
            "passive_deletes":  True,
            "order_by":         "InvoiceLineModel.line_number",
            "lazy":             "selectin",
        })


class InvoiceLineModel(SQLModel, table=True):
    """Persist one ordered invoice line before VAT."""

    __tablename__ 	= settings.invoice_lines_tablename
    __table_args__ 	= (UniqueConstraint("invoice_id", "line_number", name="uq_invoice_line_position"),)

    # IDENTIFICATION AND RELATION
    line_id: UUID | None = Field(
        default             = None,
        primary_key         = True,
        sa_column_kwargs    = {"server_default": text("gen_random_uuid()")},
    )

    invoice_id: UUID = Field(sa_column = Column(ForeignKey(f"{settings.invoices_tablename}.invoice_id", ondelete="CASCADE"),
         nullable=False))

    # Position assigned by the repository, starting at one.
    line_number: int = Field(nullable=False)

    # BUSINESS DATA
    description: str = Field(max_length = INVOICE_DESCRIPTION_MAX_LENGTH, nullable = False)

    quantity: Decimal = Field(
        max_digits      = INVOICE_QUANTITY_MAX_DIGITS,
        decimal_places  = INVOICE_QUANTITY_DECIMAL_PLACES,
        nullable        = False)

    # Unit price before VAT.
    unit_price: Decimal = Field(
        max_digits      = INVOICE_AMOUNT_MAX_DIGITS,
        decimal_places  = INVOICE_AMOUNT_DECIMAL_PLACES,
        nullable        = False)

    # Discount applied to the complete line, when indicated.
    discount_amount: Decimal | None = Field(default=None,
        sa_column	= Column(Numeric(INVOICE_AMOUNT_MAX_DIGITS, INVOICE_AMOUNT_DECIMAL_PLACES),
        nullable	= True))
    
    # Net amount after discounts and before VAT.
    total: Decimal = Field(
        max_digits      = INVOICE_AMOUNT_MAX_DIGITS,
        decimal_places  = INVOICE_AMOUNT_DECIMAL_PLACES,
        nullable        = False)

    # PARENT INVOICE
    invoice: InvoiceModel = Relationship(back_populates="lines")


class DeliveryNoteModel(SQLModel, table=True):
    """Persist delivery note references, company relations, dates, and amounts."""

    __tablename__ = settings.delivery_notes_tablename

    # Prevent duplicate references for the same supplier.
    __table_args__ = (UniqueConstraint("supplier_id", "delivery_reference_number", name="uq_delivery_supplier_reference"),)

    # IDENTIFICATION AND RELATIONS
    delivery_id: UUID | None = Field(
        default             = None,
        primary_key         = True,
        sa_column_kwargs    = {"server_default": text("gen_random_uuid()")},
    )

    document_id: UUID | None = Field(
        default     = None,
        sa_column   = Column(ForeignKey(f"{settings.documents_tablename}.document_id", ondelete="CASCADE"),
            unique = True, nullable = True))

    supplier_id: UUID = Field(foreign_key=f"{settings.companies_tablename}.company_id", nullable=False)
    receiver_id: UUID = Field(foreign_key = f"{settings.companies_tablename}.company_id", nullable=False)

    # BUSINESS REFERENCE
    delivery_reference_number: str = Field(max_length=DELIVERY_REFERENCE_MAX_LENGTH, nullable=False)

    # BUSINESS DATE
    delivery_date: date = Field(nullable=False)

    # FINANCIAL TOTALS
    delivery_base_amount: Decimal = Field(
        max_digits      = DELIVERY_AMOUNT_MAX_DIGITS,
        decimal_places  = DELIVERY_AMOUNT_DECIMAL_PLACES,
        nullable        = False)

    vat_percentage: Decimal = Field(
        max_digits      = DELIVERY_VAT_PERCENTAGE_MAX_DIGITS,
        decimal_places  = DELIVERY_VAT_PERCENTAGE_DECIMAL_PLACES,
        nullable        = False)

    vat_amount: Decimal = Field(
        max_digits      = DELIVERY_AMOUNT_MAX_DIGITS,
        decimal_places  = DELIVERY_AMOUNT_DECIMAL_PLACES,
        nullable        = False)

    total: Decimal = Field(
        max_digits      = DELIVERY_AMOUNT_MAX_DIGITS,
        decimal_places  = DELIVERY_AMOUNT_DECIMAL_PLACES,
        nullable        = False)

    # PERSISTENCE TIMESTAMPS

    created_at: datetime = Field(default_factory = _utc_now,
        sa_column = Column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")))

    updated_at: datetime = Field(default_factory = _utc_now,
        sa_column = Column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")))


# USER MANAGEMENT

class UserModel(SQLModel, table=True):
    """Persist user credentials, profile, permissions, and authentication settings."""

    __tablename__ = settings.users_tablename

    user_id: UUID | None = Field(
        default				= None,
        primary_key			= True,
        sa_column_kwargs	= {"server_default": text("gen_random_uuid()")})

    email:				str = Field(unique=True, index=True, nullable=False)
    hashed_password:	str
    full_name:			str = Field(min_length=1, max_length=FULL_NAME_MAX_LENGTH)
    avatar_path:		str | None = None

    # OAuth identifier of the linked Google account.
    # Google provides this stable account identifier through the OIDC sub attribute.
    google_sub:	str | None = Field(default=None, max_length=255, unique=True)

    # Two-factor authentication activation status.
    two_factor_enabled:	bool = Field(default=False, nullable=False)

    role:		UserRole = Field(default=UserRole.USER, nullable=False)
    is_active:	bool = Field(default=True, nullable=False)

    created_at:	datetime = Field(default_factory=_utc_now)
    updated_at:	datetime = Field(default_factory=_utc_now)

    @property
    def google_linked(self) -> bool:
        """Report whether a Google account is linked without exposing its identifier."""
        return self.google_sub is not None


# REGISTRATION INVITATIONS

class RegistrationInvitationModel(SQLModel, table=True):
    """Persist temporary invitations used to register user accounts."""

    __tablename__ = settings.reg_invitations_tablename

    invitation_id: UUID = Field(
        default_factory		= uuid4,
        primary_key			= True,
        sa_column_kwargs	= {"server_default": text("gen_random_uuid()")} )

    email:		str = Field(unique=True, max_length=255, nullable=False)
    code_hash:	str = Field(max_length=64, nullable=False)

    expires_at:	datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    attempts:	int = Field(default=0, nullable=False)

    consumed_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True), nullable=True))

    issued_at: datetime = Field(
        default_factory	= _utc_now,
        sa_column		= Column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")))


# TWO-FACTOR AUTHENTICATION

class AuthChallengeModel(SQLModel, table=True):
    """Persist pending authentication challenges and verification attempts."""

    __tablename__ = settings.aut_challenges_tablename

    challenge_id: UUID | None = Field(
        default				= None,
        primary_key			= True,
        sa_column_kwargs	= {"server_default": text("gen_random_uuid()")})

    user_id: UUID = Field(sa_column=Column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True))

    # OTP HMAC-SHA256 hash represented by 64 hexadecimal characters.
    code_hash:	str = Field(max_length=64, nullable=False)

    expires_at:	datetime = Field(nullable=False)	# Deadline for using the code.

    # Number of failed verification attempts.
    attempts:		int = Field(default=0, nullable=False)

    # A value prevents challenge reuse.
    consumed_at:	datetime | None = Field(default=None, nullable=True)	
    # Prevent using a challenge for another operation.
    purpose:		ChallengePurpose = Field(nullable=False)	

    created_at:	datetime = Field(default_factory=_utc_now, nullable=False)

