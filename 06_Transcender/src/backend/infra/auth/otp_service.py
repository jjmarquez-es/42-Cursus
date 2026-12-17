"""Generate OTP codes and verify their cryptographic hashes."""

import hashlib
import hmac
import secrets
from uuid import UUID

from services.core.config import settings


class OTPService:
    """Generate numeric verification codes and their HMAC-SHA256 hashes."""

    def generate_code(self) -> str:
        """Generate a numeric OTP using the current configured length."""

        code_length	= settings.OTP_LENGTH
        code		= f"{secrets.randbelow(10 ** code_length):0{code_length}d}"
        return code

    def generate_code_hash(self, auth_id: UUID, code: str) -> str:
        """Generate an HMAC-SHA256 hash bound to a challenge or registration invitation."""

        secret_key = settings.TWO_FACTOR_SECRET_KEY
        if not secret_key or len(secret_key.encode("utf-8")) < 32:
            raise RuntimeError("TWO_FACTOR_SECRET_KEY must contain at least 32 bytes.")

        message = f"{auth_id}:{code}".encode("utf-8")

        code_hash = hmac.new(secret_key.encode("utf-8"), message, hashlib.sha256).hexdigest()
        return code_hash

    def verify_code_hash(self, auth_id: UUID, code: str, stored_hash: str) -> bool:
        """Verify a code hash using a constant-time comparison."""

        # Calculate the HMAC of the supplied code.
        candidate_hash = self.generate_code_hash(auth_id, code)

        return hmac.compare_digest(stored_hash, candidate_hash)


# Global instance.
otp_service = OTPService()