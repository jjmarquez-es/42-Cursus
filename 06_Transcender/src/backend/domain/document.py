"""Define the metadata associated with a received document."""

from datetime import datetime
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from domain.enums import DocumentSource

def normalize_document_text(value: str) -> str:
    """Trim document text and reject non-string or blank values."""

    if not isinstance(value, str):
        raise ValueError("The value must be a string.")
    
    value = value.strip()
    if not value:
        raise ValueError("The value cannot be empty.")
    return value

class DocumentEnvelope(BaseModel):
    """Describe document metadata without performing security, storage, or database operations."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    document_id:	UUID	# Document identifier.
    filename:		str = Field(min_length=1, max_length=255)	# Original filename.
    storage_path:	Path	# Stored file location.

    # Technical metadata.
    mime_type:		str = Field(min_length=1)
    size_bytes:		int = Field(gt=0)
    hash_sha256:	str = Field(pattern=r"^[a-f0-9]{64}$")

    source:			DocumentSource	# Document intake channel.
    received_at:	datetime		# Reception timestamp.
    updated_at:		datetime		# Last update timestamp.