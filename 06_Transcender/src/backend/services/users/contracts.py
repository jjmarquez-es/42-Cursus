"""Request and response contracts for user management and registration."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from domain.user import UserRole, PASSWORD_MIN_LENGTH, PASSWORD_MAX_LENGTH, FULL_NAME_MAX_LENGTH, normalize_email, validate_new_password

from services.core.config import settings
from services.documents.contracts import DocumentResponse 

### SEARCH OPTIONS

# Fields available to administrators for sorting search results.
UserSortField = Literal["full_name", "email", "role", "is_active", "created_at"]


### RESPONSE CONTRACTS

class UserResponse(BaseModel):
    """Public user representation that excludes passwords and password hashes."""

    # Allow building responses from domain objects and ORM models.
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    user_id:	UUID

    email:		EmailStr
    full_name:	str

    two_factor_enabled:	bool
    google_linked:		bool

    role:		UserRole
    is_active:	bool

    created_at:	datetime
    updated_at:	datetime

class UserListResponse(BaseModel):
    """Paginated user search results."""

    model_config = ConfigDict(extra="forbid")
    items:	list[UserResponse]
    total:	int = Field(ge=0)
    skip:	int = Field(ge=0)
    limit:	int = Field(gt=0)

### GDPR Compliance -> PERSONAL DATA EXPORT

class UserInvitationExportResponse(BaseModel):
    """Export invitation metadata without the verification code hash."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    invitation_id:	UUID
    email:			EmailStr

    issued_at:		datetime
    expires_at:		datetime
    consumed_at:	datetime | None

class UserDataExportResponse(BaseModel):
    """Represent the authenticated user's personal data export."""

    model_config = ConfigDict(extra="forbid")

    format_version:	Literal["1.0"] = "1.0"
    exported_at:	datetime

    account:		UserResponse
    documents:		list[DocumentResponse]
    invitation:		UserInvitationExportResponse | None

# ACCOUNT DELETION

class ConfirmAccountDeletionRequest(BaseModel):
    """Require a verification code and explicit account deletion confirmation."""

    model_config = ConfigDict(extra="forbid")

    challenge_id:	UUID
    code:			str 	= Field(min_length=settings.OTP_LENGTH, max_length=settings.OTP_LENGTH, pattern=r"^[0-9]+$")
    confirmation:	bool 	= Field(strict=True)

    @field_validator("confirmation")
    @classmethod
    def require_confirmation(cls, value: bool) -> bool:
        """Reject account deletion unless explicitly confirmed."""
        if not value:
            raise ValueError("Account deletion must be explicitly confirmed.")
        return value    

### REQUEST CONTRACTS

class CreateUserRequest(BaseModel):
    """Data required to create a user account."""

    model_config = ConfigDict(extra="forbid")
    email:		EmailStr
    password:	str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
    full_name:	str = Field(min_length=1, max_length=FULL_NAME_MAX_LENGTH)

    @field_validator("email")
    @classmethod
    def normalize_email_address(cls, value: EmailStr) -> str:
        """Normalize the email address using the shared domain rule."""
        return normalize_email(str(value))

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        """Apply the domain policy to the new account password."""
        return validate_new_password(value)

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        """Trim the full name and reject blank values."""
        value = value.strip()	# Remove leading and trailing whitespace.
        if not value:
            raise ValueError("full_name cannot be empty")
        return value

class UpdateUserRequest(BaseModel):
    """Profile fields that can be updated without changing role, status, or password."""

    model_config = ConfigDict(extra="forbid")
    full_name:	str | None = Field(default=None, min_length=1, max_length=FULL_NAME_MAX_LENGTH)

    # The full name may be omitted, but explicit null values are not allowed.
    @model_validator(mode="before")
    @classmethod
    def reject_null_fields(cls, data: Any) -> Any:
        """Allow omitted profile fields but reject explicit null values."""
        if isinstance(data, dict):
            if "full_name" in data and data["full_name"] is None:
                raise ValueError("full_name cannot be null")
        return data

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str | None) -> str | None:
        """Trim a provided full name and reject blank values."""
        if value is None:
            return value

        value = value.strip()
        if not value:
            raise ValueError("full_name cannot be empty")
        return value


class UpdateUserEmailRequest(BaseModel):
    """New email address assigned by an administrator."""

    model_config = ConfigDict(extra="forbid")    
    email:	EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email_address(cls, value: EmailStr) -> str:
        """Normalize the email address using the shared domain rule."""
        return normalize_email(str(value))


class UpdateUserRoleRequest(BaseModel):
    """New role assigned to a user."""
    model_config = ConfigDict(extra="forbid")
    role:	UserRole


class UpdateUserStatusRequest(BaseModel):
    """New activation status assigned to a user."""
    model_config = ConfigDict(extra="forbid")
    is_active:	bool


class ResetUserPasswordRequest(BaseModel):
    """New password assigned by an administrator without requiring the current password."""
    model_config = ConfigDict(extra="forbid")
    new_password:	str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)

    @field_validator("new_password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        """Apply the domain policy to the replacement password."""
        return validate_new_password(value)


class ChangeUserPasswordRequest(BaseModel):
    """Current and new passwords provided by the account owner."""
    model_config = ConfigDict(extra="forbid")
    current_password:	str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)
    new_password:		str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)

    @field_validator("new_password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        """Apply the domain policy to the newly chosen password."""
        return validate_new_password(value)


# INVITATION REGISTRATION

class InviteUserRequest(BaseModel):
    """Email address to which an administrator sends a registration invitation."""

    model_config = ConfigDict(extra="forbid")
    email:	EmailStr = Field(max_length=255)

    @field_validator("email")
    @classmethod
    def normalize_email_address(cls, value: EmailStr) -> str:
        """Normalize the email address using the shared domain rule."""
        return normalize_email(str(value))


class RegisterUserRequest(CreateUserRequest):
    """User registration data and invitation code received by email."""

    # Inherit extra="forbid" and the validators from CreateUserRequest.
    email:				EmailStr = Field(max_length=255)
    invitation_code:	str = Field(min_length=settings.OTP_LENGTH, max_length=settings.OTP_LENGTH, pattern=r"^[0-9]+$")
    