"""Define domain classifications, processing states, and document reception outcomes."""

from enum import Enum


class DocumentType(str, Enum):
    """Identify the supported document classifications."""
    INVOICE			= "INVOICE"
    DELIVERY_NOTE	= "DELIVERY_NOTE"
    UNKNOWN			= "UNKNOWN"


class CompanyType(str, Enum):
    """Identify the business role assigned to a company."""
    SUPPLIER		= "SUPPLIER"
    SUBCONTRACTOR	= "SUBCONTRACTOR"
    CLIENT			= "CLIENT"
    OWN				= "OWN"


class ProcessStatus(str, Enum):
    """Identify the processing state of a registered document."""
    PENDING		= "PENDING"
    IN_PROGRESS	= "IN_PROGRESS"
    EXTRACTED	= "EXTRACTED"
    ERROR		= "ERROR"
    COMPLETED	= "COMPLETED"


class DocumentSource(str, Enum):
    """Identify the supported document intake channels."""
    WEB			= "web"
    TELEGRAM	= "telegram"
    EMAIL		= "email"
    FILESYSTEM	= "filesystem"


class ReceptionStatus(str, Enum):
    """Identify the outcome of a document reception operation."""
    ACCEPTED	= "accepted"	# The document is accepted and can continue through the workflow.
    DUPLICATE	= "duplicate"	# The document already exists and must not be registered again.
    REJECTED	= "rejected"	# The document fails intake requirements or a security policy.