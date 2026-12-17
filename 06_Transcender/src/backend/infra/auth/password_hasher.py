"""Generate and verify password hashes using pwdlib."""

from pwdlib import PasswordHash


class PasswordHasherService:
    """Generate and verify hashes using the configured password hashing strategy."""

    def __init__(self) -> None:
        """Initialize the password hashing configuration recommended by pwdlib."""

        self._password_hash = PasswordHash.recommended()

    def generate_password_hash(self, password: str) -> str:
        """Generate a secure hash for a password."""
        return self._password_hash.hash(password)

    def verify_password(self, password: str, hashed_password: str) -> bool:
        """Verify a password against its stored hash."""
        return self._password_hash.verify(password, hashed_password)


# Global instance.
password_hasher = PasswordHasherService()