"""Request contracts and validated query plans for chat operations."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from domain.enums import DocumentType, ProcessStatus

from services.invoices.contracts import InvoiceSortField
from services.delivery_notes.contracts import DeliveryNoteSortField
from services.documents.contracts import DocumentSortField


# CATALOG OPTIONS

CHAT_MAX_RESULTS 	= 50
ChatSortOrder 		= Literal["asc", "desc"]
ChatCatalogStatus 	= Literal["ready", "clarification", "unsupported"]

# SHARED SEARCH OPTIONS

class ChatSearchRequest(BaseModel):
    """Common filters for the catalog's paginated search operations."""

    model_config = ConfigDict(extra="forbid")

    search_term: str | None = Field(default=None, max_length=255)

    start_date: date | None = None
    end_date:   date | None = None

    skip:       int = Field(default=0, ge=0, strict=True)
    limit:      int = Field(default=20, ge=1, le=CHAT_MAX_RESULTS, strict=True)
    sort_order: ChatSortOrder = "desc"

    @field_validator("search_term")
    @classmethod
    def normalize_search_term(cls, value: str | None) -> str | None:
        """Trim optional search text and normalize blank values."""        
        if value is None:
            return None
        return value.strip() or None

    @model_validator(mode="after")
    def validate_date_range(self) -> "ChatSearchRequest":
        """Reject a search interval whose start follows its end."""
        if self.start_date is not None and self.end_date is not None:
            if self.start_date > self.end_date:
                raise ValueError("start_date cannot be later than end_date.")
        return self


# INVOICE OPERATIONS

class ChatListInvoicesRequest(ChatSearchRequest):
    """List invoices using the existing invoice search filters."""

    operation: 	Literal["list_invoices"]

    emitter_id:  UUID | None = None
    receiver_id: UUID | None = None

    sort_by: 	InvoiceSortField = "invoice_date"


class ChatGetInvoiceRequest(BaseModel):
    """Retrieve an invoice and its lines using its registered identifier."""

    model_config = ConfigDict(extra="forbid")

    operation:  Literal["get_invoice"]
    invoice_id: UUID


# DELIVERY NOTE OPERATIONS

class ChatListDeliveryNotesRequest(ChatSearchRequest):
    """List delivery notes using the existing search filters."""

    operation: Literal["list_delivery_notes"]

    supplier_id: UUID | None = None
    receiver_id: UUID | None = None

    sort_by: DeliveryNoteSortField = "delivery_date"


class ChatGetDeliveryNoteRequest(BaseModel):
    """Retrieve a delivery note using its registered identifier."""

    model_config = ConfigDict(extra="forbid")

    operation:   Literal["get_delivery_note"]
    delivery_id: UUID


# DOCUMENT OPERATIONS

class ChatSearchDocumentsRequest(ChatSearchRequest):
    """Search public document metadata within the caller's access scope."""

    operation: Literal["search_documents"]

    document_type: DocumentType | None = None
    status:        ProcessStatus | None = None

    sort_by: DocumentSortField = "received_at"


# EXECUTABLE CATALOG REQUEST

ChatCatalogRequest = Annotated[
    ChatListInvoicesRequest
    | ChatGetInvoiceRequest
    | ChatListDeliveryNotesRequest
    | ChatGetDeliveryNoteRequest
    | ChatSearchDocumentsRequest,
    Field(discriminator="operation") ]


# AI INTERPRETATION RESPONSE

class ChatCatalogResponse(BaseModel):
    """Represent an executable request or a non-executable interpretation."""

    model_config = ConfigDict(extra="forbid")

    status:  ChatCatalogStatus
    request: ChatCatalogRequest | None = None
    message: str | None = Field(default=None, max_length=1000)

    @field_validator("message")
    @classmethod
    def normalize_message(cls, value: str | None) -> str | None:
        """Trim an optional clarification or unsupported-request message."""
        if value is None:
            return None
        return value.strip() or None

    @model_validator(mode="after")
    def validate_interpretation(self) -> "ChatCatalogResponse":
        """Require a query for ready plans and a message for other outcomes."""

        if self.status == "ready":
            if self.request is None:
                raise ValueError("A ready response must contain a catalog request.")
            if self.message is not None:
                raise ValueError("A ready response cannot contain a message.")
        # status -> clarification / unsupported
        else:
            if self.request is not None:
                raise ValueError("A non-ready response cannot contain a catalog request.")
            if self.message is None:
                raise ValueError("A non-ready response must contain a message.")
        return self