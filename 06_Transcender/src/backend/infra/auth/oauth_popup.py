"""Build HTTP responses for Google OAuth popup flows."""

import json
from typing import Any

from fastapi.responses import HTMLResponse

from services.core.config import settings


class GoogleOAuthPopupService:
    """Build popup responses that communicate Google authentication results."""

    def create_response(self, success: bool, data: dict[str, Any]) -> HTMLResponse:
        """Build the HTML response that sends the operation result to the frontend."""

        # Escape less-than characters to prevent HTML injection into the script block.
        serialized_message = json.dumps({
            "type":		"google-auth-result",
            "success":	success,
            "data":		data,
        }).replace("<", "\\u003c")

        html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>Google Authentication</title>
    </head>
    <body>
        <script>
            const message = {serialized_message};

            if (window.opener) {{
                window.opener.postMessage(
                    message,
                    {json.dumps(settings.FRONTEND_ORIGIN)}
                );
            }}

            window.close();
        </script>
    </body>
    </html>
    """
        return HTMLResponse(content=html)


# Global instance.
google_oauth_popup_service = GoogleOAuthPopupService()