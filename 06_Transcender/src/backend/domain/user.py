"""Define user domain data, shared constraints, and authentication challenge purposes."""

from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, EmailStr
from string import ascii_lowercase, ascii_uppercase, digits, punctuation


# DOMAIN CONSTANTS
PASSWORD_MIN_LENGTH:	int = 8
PASSWORD_MAX_LENGTH:	int = 128
FULL_NAME_MAX_LENGTH:	int = 255  # Match the database VARCHAR(255) limit.

# PASSWORD VALIDATION
def validate_new_password(password: str) -> str:
    """Validate a newly chosen password without modifying it."""

    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        raise ValueError("The password must be between 8 and 128 characters long.")

    required_groups = (
        (ascii_uppercase, "an uppercase letter (A-Z)"),
        (ascii_lowercase, "a lowercase letter (a-z)"),
        (digits, "a number (0-9)"),
        (punctuation, "an ASCII symbol") )

    for (characters, requirement) in required_groups:
        if not any(character in characters for character in password):
            raise ValueError(f"The password must include at least {requirement}.")
    return password

# EMAIL NORMALIZATION
def normalize_email(email: str) -> str:
    """Remove surrounding whitespace and normalize the email address to lowercase."""
    return email.strip().lower()


# USER DOMAIN MODELS
class UserRole(str, Enum):
    """Identify the authorization roles supported by the application."""
    
    ADMIN				= "ADMIN"				# System and user administration.
    DOCUMENT_MANAGER	= "DOCUMENT_MANAGER"	# Document processing, review, and validation.
    DOCUMENT_READER		= "DOCUMENT_READER"		# Access to authorized documents.
    USER				= "USER"				# Internal user with access to authorized documents.

# SHARED DOCUMENT ROLE GROUPS
DOCUMENT_READ_ROLES: 	tuple[UserRole, ...] = (UserRole.ADMIN, UserRole.DOCUMENT_MANAGER, UserRole.DOCUMENT_READER)
DOCUMENT_MANAGE_ROLES: 	tuple[UserRole, ...] = (UserRole.ADMIN, UserRole.DOCUMENT_MANAGER)


class User(BaseModel):
    """Represent a user shared by application use cases."""

    model_config = ConfigDict( extra = "forbid", frozen	= True, from_attributes	= True )
    
    user_id:		UUID

    email:			EmailStr = Field(max_length=255)
    full_name:		str = Field(min_length=1, max_length=FULL_NAME_MAX_LENGTH)
    avatar_path:	str | None = None

    two_factor_enabled: bool = False
    google_linked:		bool

    role:		UserRole
    is_active:	bool

    created_at:	datetime
    updated_at:	datetime


# Business rules enforced across application services and persistence:
# - A user cannot have two identities with the same email under the uniqueness policy.
# - An inactive user cannot sign in.
# - An ordinary user cannot grant themselves administrator privileges.
# - A user can update only the permitted fields of their own profile.


# AUTHENTICATION CHALLENGE PURPOSES
class ChallengePurpose(str, Enum):
    """Identify the purpose of a pending authentication challenge."""
    
    LOGIN			= "LOGIN"
    ENABLE_2FA		= "ENABLE_2FA"
    DISABLE_2FA		= "DISABLE_2FA"
    DELETE_ACCOUNT	= "DELETE_ACCOUNT"