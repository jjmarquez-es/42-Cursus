"""Google authentication and account linking."""

import logging
from uuid import UUID

from fastapi import HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session
from starlette.requests import Request

from domain.user import User

from services.core.config import settings
from services.auth.contracts import LoginResponse
from services.auth.two_factor_auth import TwoFactorAuth
from services.notifications.notification import NotificationService

from repository.repositories.user import UserRepository

from infra.auth.oauth import google_oauth_service
from infra.auth.jwt_token import jwt_token_service

logger = logging.getLogger(__name__)


class AuthenticateGoogle:
    """Manage Google authentication and account linking."""

    @staticmethod
    async def start_login(request: Request) -> RedirectResponse:
        """Start Google authentication and return the authorization redirect."""
        try:
            redirect_response = await google_oauth_service.authorize_redirect(request, settings.GOOGLE_REDIRECT_URI)
            return redirect_response
        except RuntimeError:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Google authentication is not available.")
        except HTTPException:
            raise
        except Exception:
            logger.exception("Could not start Google authentication.")
            raise

    @staticmethod
    async def authenticate(request: Request, session: Session) -> LoginResponse:
        """Verify the Google identity and return a login challenge or an access token."""
        try:
            user = await AuthenticateGoogle._authenticate_identity(request, session)

            # TWO FACTOR AUTHENTICATION
            if user.two_factor_enabled:
                challenge_id = await TwoFactorAuth.request_login_challenge_async(session, user)
                response = LoginResponse(requires_2fa=True, challenge_id=challenge_id)
                return response

            # Generate an access token directly when two-factor authentication is disabled.
            access_token = jwt_token_service.create_access_token(str(user.user_id))

            response = LoginResponse(requires_2fa=False, access_token=access_token, token_type="bearer")
            return response
        except HTTPException:
            raise
        except Exception:
            logger.exception("Unexpected error during Google authentication.")
            raise

    @staticmethod
    async def start_link(request: Request, session: Session, user: User) -> RedirectResponse:
        """Start linking a Google account to the authenticated local user."""
        try:
            user_model = UserRepository.get_by_id(session, user.user_id)

            if user_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")

            if not user_model.is_active:
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Inactive users cannot link Google accounts.")

            if user_model.google_sub is not None:
                raise HTTPException(status.HTTP_409_CONFLICT, "A Google account is already linked.")

            # Temporarily store the local identity requesting the link.
            request.session["google_link_user_id"] = str(user.user_id)

            try:
                redirect_response = await google_oauth_service.authorize_redirect(request, settings.GOOGLE_LINK_REDIRECT_URI)
                return redirect_response
            except RuntimeError:
                request.session.pop("google_link_user_id", None)
                raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Google authentication is not available.")

        except HTTPException:
            raise
        except Exception:
            logger.exception(f"Could not start Google account linking. user_id={user.user_id}")
            raise

    @staticmethod
    async def link_account(request: Request, session: Session) -> None:
        """Link the verified Google identity to the local user who initiated the process."""
        try:
            # Retrieve and consume the local identity stored when linking started.
            user_id = AuthenticateGoogle._consume_link_user_id(request)

            # Retrieve the verified Google identity.
            try:
                userinfo = await google_oauth_service.get_userinfo(request)
            except RuntimeError:
                raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Google authentication is not available.")
            except ValueError:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google authentication.")

            google_sub = userinfo.get("sub")
            if not isinstance(google_sub, str) or not google_sub:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google identity.")

            # Retrieve the local user who initiated the linking process.
            user_model = UserRepository.get_by_id(session, user_id)
            if user_model is None or not user_model.is_active:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "The local user does not exist or is inactive.")

            if user_model.google_sub:
                raise HTTPException(status.HTTP_409_CONFLICT, "A Google account is already linked to this user.")

            # Check that the Google identity is not linked to another user.
            linked_user_model = UserRepository.get_by_google_sub(session, google_sub)
            if linked_user_model is not None:
                raise HTTPException(status.HTTP_409_CONFLICT, "This Google account is already linked to another user.")

            recipient_email = user_model.email

            # Persist the account link.
            try:
                UserRepository.set_google_sub(session, user_model, google_sub)
                session.commit()
            except IntegrityError:
                session.rollback()
                raise HTTPException(status.HTTP_409_CONFLICT, "This Google account is already linked to another user.")
            except Exception:
                session.rollback()
                raise

        except HTTPException:
            raise
        except Exception:
            logger.exception("Unexpected error during Google account linking.")
            raise

        await NotificationService.notify_account_change_async(recipient_email, "Google account linked")

    @staticmethod
    def unlink_account(session: Session, user: User) -> None:
        """Unlink the Google account from the authenticated local user."""
        try:
            if not user.is_active:
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Inactive users cannot unlink Google accounts.")

            user_model = UserRepository.get_by_id(session, user.user_id)
            if user_model is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")
            if user_model.google_sub is None:
                raise HTTPException(status.HTTP_409_CONFLICT, "This user does not have a Google account linked.")

            recipient_email = user.email

            try:
                UserRepository.set_google_sub(session, user_model, google_sub=None)
                session.commit()
            except Exception:
                session.rollback()
                raise

        except HTTPException:
            raise
        except Exception:
            logger.exception(f"Could not unlink Google account. user_id={user.user_id}")
            raise

        NotificationService.notify_account_change(recipient_email, "Google account unlinked")

    @staticmethod
    async def _authenticate_identity(request: Request, session: Session) -> User:
        """Verify the Google identity and return the active linked domain user."""

        credentials_exception = HTTPException(
            status_code	= status.HTTP_401_UNAUTHORIZED,
            detail		= "Invalid Google identity.",
            headers		= {"WWW-Authenticate": "Bearer"},
        )

        try:
            userinfo = await google_oauth_service.get_userinfo(request)
        except RuntimeError:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Google authentication is not available.")
        except ValueError:
            raise credentials_exception

        google_sub = userinfo.get("sub")
        if not isinstance(google_sub, str) or not google_sub:
            raise credentials_exception

        # Find the local user through their linked Google identity.
        user_model = UserRepository.get_by_google_sub(session, google_sub)
        if user_model is None or not user_model.is_active:
            raise credentials_exception

        # Convert the persistence model to the domain model.
        user = User.model_validate(user_model)
        return user

    @staticmethod
    def _consume_link_user_id(request: Request) -> UUID:
        """Consume the linking session and return its local user identifier."""

        user_id = request.session.pop("google_link_user_id", None)
        if not user_id:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google account linking session is missing or expired.")

        try:
            user_id = UUID(user_id)
        except (ValueError, TypeError):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google account linking session.")

        return user_id