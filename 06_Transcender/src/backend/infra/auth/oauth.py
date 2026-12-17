"""Manage Google OAuth and OpenID Connect integration."""

import logging
from typing import Any

from authlib.integrations.base_client.errors import OAuthError
from authlib.integrations.starlette_client import OAuth, StarletteOAuth2App
from starlette.requests import Request
from starlette.responses import RedirectResponse

from services.core.config import settings


logger = logging.getLogger(__name__)


class GoogleOAuthService:
    """Configure Google authentication and delegate OAuth operations to Authlib."""

    # Capture the discovery URL during class definition.
    GOOGLE_DISCOVERY_URL: str = settings.GOOGLE_DISCOVERY_URL

    def __init__(self) -> None:
        """Initialize the OAuth registry without configuring the provider yet."""

        self._oauth			= OAuth()
        self._configured	= False

    # TODO: Revisar la obligatoriedad de la inicialización OAuth cuando estén disponibles las credenciales.
    def configure(self) -> bool:
        """Register Google when all required configuration values are available."""

        # Avoid registering the provider more than once.
        if self._configured:
            return True

        required_settings = {
            "GOOGLE_CLIENT_ID":			settings.GOOGLE_CLIENT_ID,
            "GOOGLE_CLIENT_SECRET":		settings.GOOGLE_CLIENT_SECRET,
            "GOOGLE_REDIRECT_URI":		settings.GOOGLE_REDIRECT_URI,
            "GOOGLE_LINK_REDIRECT_URI":	settings.GOOGLE_LINK_REDIRECT_URI,
        }

        missing_settings = [name for name, value in required_settings.items() if not value]
        if missing_settings:
            logger.info(f"Google OAuth disabled. Missing configuration: {', '.join(missing_settings)}")
            return False

        # Request OpenID identity, email, and profile information.
        # The application identifies linked accounts through sub, not email.
        self._oauth.register(
            name				= "google",
            client_id			= settings.GOOGLE_CLIENT_ID,
            client_secret		= settings.GOOGLE_CLIENT_SECRET,
            server_metadata_url	= self.GOOGLE_DISCOVERY_URL,
            client_kwargs		= {"scope": "openid email profile"},
        )
        self._configured = True
        logger.info("Google OAuth provider registered successfully.")
        return True

    def get_client(self) -> StarletteOAuth2App:
        """Return the Google client or reject access before provider configuration."""

        if not self._configured:
            raise RuntimeError("Google's OAuth service is not configured.")
        return self._oauth.create_client("google")

    async def authorize_redirect(self, request: Request, redirect_uri: str) -> RedirectResponse:
        """Start Google authorization and return the browser redirect response."""

        google = self.get_client()
        redirect_response = await google.authorize_redirect(request, redirect_uri)
        return redirect_response

    async def get_userinfo(self, request: Request) -> dict[str, Any]:
        """Exchange the authorization code and retrieve the verified identity."""

        google = self.get_client()

        try:
            token = await google.authorize_access_token(request)
        except OAuthError as error:
            raise ValueError("Google OAuth authentication failed.") from error

        userinfo = token.get("userinfo")
        if not userinfo:
            raise ValueError("Google did not return valid user information.")

        return dict(userinfo)


# Global instance.
google_oauth_service = GoogleOAuthService()
