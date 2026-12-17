"""Define the result and consistency rules of a document reception operation."""

from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, model_validator

from domain.document import DocumentEnvelope
from domain.enums import ReceptionStatus


class DocumentReceptionResult(BaseModel):
    """Represent an accepted, duplicate, or rejected document reception."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status:					ReceptionStatus
    envelope:				DocumentEnvelope | None = None
    existing_document_id:	UUID | None = None
    reason_code:			str | None = None

    @model_validator(mode="after")
    def validate_result(self) -> Self:
        """Require the fields associated with the outcome and reject conflicting data."""

        if self.status == ReceptionStatus.ACCEPTED:
            if self.envelope is None:
                raise ValueError("Un documento aceptado debe incluir su envelope.")

            if self.existing_document_id is not None or self.reason_code:
                raise ValueError("Un resultado aceptado no puede incluir datos de rechazo o duplicidad.")

        elif self.status == ReceptionStatus.DUPLICATE:
            if self.existing_document_id is None:
                raise ValueError("Un duplicado debe identificar el documento existente.")

            if self.envelope is not None or self.reason_code:
                raise ValueError("Un duplicado no debe incluir un envelope nuevo ni un motivo de rechazo.")

        elif self.status == ReceptionStatus.REJECTED:
            if not self.reason_code:
                raise ValueError("Un rechazo debe incluir un código de motivo.")

            if self.envelope is not None or self.existing_document_id is not None:
                raise ValueError("Un documento rechazado no puede producir un envelope aceptado ni identificarse como duplicado.")

        return self