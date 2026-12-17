"""Authentication and authorization dependencies for API endpoints."""

import logging
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from domain.user import DOCUMENT_READ_ROLES, DOCUMENT_MANAGE_ROLES, User, UserRole

from repository.database import DatabaseSession
from repository.repositories.user import UserRepository

from infra.auth.jwt_token import jwt_token_service


logger = logging.getLogger(__name__)


# AUTHENTICATION

# Extract the JWT access token from the client's HTTP request.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


# Resolve the identity of the user making the HTTP request.
def get_current_user(token:	Annotated[str, Depends(oauth2_scheme)], session: DatabaseSession) -> User:
    """Resolve the active authenticated user from the access token."""
    
    try:
        credentials_exception = HTTPException(status.HTTP_401_UNAUTHORIZED, "The credentials could not be validated.",
            headers		= {"WWW-Authenticate": "Bearer"})

        # Retrieve the user identifier from the JWT.
        try:
            user_id = jwt_token_service.get_user_id_from_token(token)
        except ValueError:
            raise credentials_exception

        # Retrieve the local user.
        user_model = UserRepository.get_by_id(session, user_id)
        if user_model is None or not user_model.is_active:
            raise credentials_exception

        # Return the domain user to the operation requesting authentication.
        user = User.model_validate(user_model)
        return user
    except HTTPException:
        raise
    except Exception:
        logger.exception("Could not resolve the authenticated user.")
        raise


# Typed dependency representing the authenticated user.
CurrentUser = Annotated[User, Depends(get_current_user)]

# AUTHORIZATION

# Accept a variable number of allowed roles.
# Callable[[User], User] describes a dependency that receives and returns a User.
def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    """Build a dependency requiring one of the specified roles."""

    if not allowed_roles:
        raise ValueError("At least one role must be specified.")

    def role_checker(current_user: CurrentUser) -> User:
        """Require the authenticated user to have one of the allowed roles."""
        if current_user.role not in allowed_roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions.")
        return current_user
    return role_checker


# AUTHORIZATION GROUP ALIASES

# System administration.
AdminUser = Annotated[User, Depends(require_roles(UserRole.ADMIN))]

# Document management and processing.
CanManageDocuments = Annotated[User, Depends(require_roles(*DOCUMENT_MANAGE_ROLES))]
# Access to all documents.
CanReadAllDocuments = Annotated[User, Depends(require_roles(*DOCUMENT_READ_ROLES))]

# Individual document uploads. 
CanUploadDocuments = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.DOCUMENT_MANAGER, UserRole.USER))]
CanExportDocuments = Annotated[User, Depends(require_roles(*DOCUMENT_MANAGE_ROLES))]
CanImportDocuments = Annotated[User, Depends(require_roles(*DOCUMENT_MANAGE_ROLES))]

# Invoice consultation.
CanReadInvoices = Annotated[User, Depends(require_roles(*DOCUMENT_READ_ROLES))]
# Invoice creation, replacement, and deletion.
CanManageInvoices = Annotated[User, Depends(require_roles(*DOCUMENT_MANAGE_ROLES))]

# Delivery note consultation.
CanReadDeliveryNotes = Annotated[User, Depends(require_roles(*DOCUMENT_READ_ROLES))]
# Delivery note creation, replacement, and deletion.
CanManageDeliveryNotes = Annotated[User, Depends(require_roles(*DOCUMENT_MANAGE_ROLES))]