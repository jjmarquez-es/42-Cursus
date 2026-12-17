"""System health checks and notification tests."""

import logging
from typing import Any

from fastapi import HTTPException, status

from repository.database import check_db_connection

from infra.security.vault import vault
from infra.notifications.telegram import telegram_service
from infra.notifications.email import email_service


logger = logging.getLogger(__name__)


class HealthySystem:
    """Provide system health checks and notification tests."""

    @staticmethod
    async def check_liveness_status() -> dict[str, str]:
        """Return the application liveness status without checking dependencies."""
        return {
            "status": "alive",
            "service": "IO_moon Backend",
        }

    @staticmethod
    async def check_readiness_status() -> dict[str, Any]:
        """Check PostgreSQL and Vault availability before accepting normal operation."""
        try:
            postgres_ok	= check_db_connection()
            vault_ok	= HealthySystem._check_vault_connection()

            dependencies = {
                "postgres": postgres_ok,
                "vault": vault_ok,
            }

            if not all(dependencies.values()):
                raise HTTPException(
                    status_code	= status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail		= {
                        "status": "not_ready",
                        "dependencies": dependencies,
                    },
                )

            return {
                "status": "ready",
                "dependencies": dependencies,
            }
        except HTTPException:
            raise
        except Exception:
            logger.exception("Could not check system readiness.")
            raise

    @staticmethod
    async def send_telegram_test(message: str) -> dict[str, str]:
        """Send a Telegram test notification and return its delivery result."""
        try:
            if await telegram_service.send_notification(message=message, force=True):
                return {
                    "status": "success",
                    "message": "Telegram message sent successfully.",
                }

            raise HTTPException(
                status_code	= status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail		= "Could not send the Telegram message.",
            )
        except HTTPException:
            raise
        except Exception:
            logger.exception("Unexpected error during Telegram notification test.")
            raise

    @staticmethod
    async def send_email_test(email: str) -> dict[str, str]:
        """Send an email test notification and return its delivery result."""
        try:
            if email_service.send_email(
                subject		= "Email Test",
                body		= "Validating the application's email service connection.",
                to_email	= email,
            ):
                return {
                    "status": "success",
                    "message": f"Email sent to {email}. Check /mail/",
                }

            raise HTTPException(
                status_code	= status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail		= "Could not send the email.",
            )
        except HTTPException:
            raise
        except Exception:
            logger.exception("Unexpected error during email notification test.")
            raise

    @staticmethod
    def _check_vault_connection() -> bool:
        """Check Vault authentication when secrets are available in memory."""

        # Check that secrets remain available in memory before contacting Vault.
        if not vault.secrets:
            return False

        # An unavailable Vault is represented as a failed readiness dependency.
        try:
            return bool(vault.client.is_authenticated())
        except Exception:
            return False