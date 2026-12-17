"""Scan files through ClamAV and return explicit technical results."""

import logging
from enum import Enum

import clamd
from pydantic import BaseModel, ConfigDict

from services.core.config import settings


logger = logging.getLogger(__name__)


class ScanStatus(Enum):
    """Identify the supported antivirus scan outcomes."""
    CLEAN		= "clean"
    INFECTED	= "infected"
    ERROR		= "error"

class ScanResult(BaseModel):
    """Describe an immutable antivirus result and its optional details."""

    model_config = ConfigDict(frozen=True)
    status:			ScanStatus
    threat_name:	str | None = None
    error_message:	str | None = None


class AntivirusService:
    """Scan files using the configured ClamAV daemon."""

    def __init__(self) -> None:
        """Capture the ClamAV connection settings when the service is initialized."""

        self.host	= settings.CLAMAV_HOST
        self.port	= int(settings.CLAMAV_PORT)

    def scan_stream(self, file_path: str) -> ScanResult:
        """Return CLEAN only after an explicit and consistent ClamAV response."""

        try:
            # Create a client for this scan and verify daemon availability.
            scanner = clamd.ClamdNetworkSocket(host=self.host, port=self.port, timeout=10)
            scanner.ping()

            with open(file_path, "rb") as scan_file:
                scan_response = scanner.instream(scan_file)

            # Expected response: {"stream": (status, detail)}.
            if not isinstance(scan_response, dict) or "stream" not in scan_response:
                logger.error("ClamAV returned an invalid response structure.")
                return ScanResult(status=ScanStatus.ERROR, error_message="Invalid antivirus response")

            # Require exactly two values in the stream result.
            stream_result = scan_response["stream"]
            if not isinstance(stream_result, tuple) or len(stream_result) != 2:
                logger.error("ClamAV returned a malformed stream result.")
                return ScanResult(status=ScanStatus.ERROR, error_message="Invalid antivirus response")

            (response_status, response_detail) = stream_result

            # Accept only known and consistent response values.
            if not isinstance(response_status, str):
                logger.error("ClamAV returned a status with an invalid type.")
                return ScanResult(status=ScanStatus.ERROR, error_message="Invalid antivirus response")

            if response_status == "OK":
                if response_detail is not None:
                    logger.error("ClamAV returned unexpected detail in an OK response.")
                    return ScanResult(status=ScanStatus.ERROR, error_message="Invalid antivirus response")

                return ScanResult(status=ScanStatus.CLEAN)

            if response_status == "FOUND":
                if not isinstance(response_detail, str) or not response_detail.strip():
                    logger.error("ClamAV detected a threat without a valid name.")
                    return ScanResult(status=ScanStatus.ERROR, error_message="Invalid antivirus response")
                logger.warning("ClamAV detected a threat.")
                return ScanResult(status=ScanStatus.INFECTED, threat_name=response_detail)

            # Reject unknown and otherwise unsupported statuses.
            logger.error(f"ClamAV returned an unknown status. status={response_status!r}")
            return ScanResult(status=ScanStatus.ERROR, error_message="Unknown antivirus response")

        except Exception:
            # Record the technical failure without exposing its details to the caller.
            logger.exception("Error during antivirus scan.")
            return ScanResult(status=ScanStatus.ERROR, error_message="Antivirus unavailable or scan failed")


# Global instance.
antivirus = AntivirusService()