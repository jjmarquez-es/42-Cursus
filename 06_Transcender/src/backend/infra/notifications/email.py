"""Send email notifications through the configured SMTP server."""

import logging
import smtplib
from email.message import EmailMessage

from starlette.concurrency import run_in_threadpool

from services.core.config import settings


logger = logging.getLogger(__name__)


class EmailService:
    """Send email synchronously or delegate SMTP work to a thread pool."""

    def send_email(self, subject: str, body: str, to_email: str = settings.TO_EMAIL) -> bool:
        """Send an email and report whether the SMTP operation succeeded."""
        try:
            smtp_server	= settings.SMTP_SERVER
            smtp_port	= int(settings.SMTP_PORT)

            message = EmailMessage()
            message.set_content(body)
            message["Subject"]	= subject
            message["From"]		= settings.FROM_EMAIL
            message["To"]		= to_email

            # Preserve the current local SMTP setup without authentication or TLS.
            with smtplib.SMTP(smtp_server, smtp_port, timeout=5) as server:
                server.send_message(message)

            logger.info("Email accepted by the SMTP server.")
            return True
        except Exception:
            logger.exception("Could not send email.")
            return False

    async def send_email_async(self, subject: str, body: str, to_email: str = settings.TO_EMAIL) -> bool:
        """Run the synchronous SMTP operation without blocking the event loop."""

        return await run_in_threadpool(self.send_email, subject=subject, body=body, to_email=to_email)


# Global instance.
email_service = EmailService()