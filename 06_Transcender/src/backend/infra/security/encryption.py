"""Encrypt and decrypt text and files using the installation's Vault-backed key."""

from cryptography.fernet import Fernet

from services.core.config import settings


class EncryptionService:
    """Use the installation encryption key without generating or replacing secrets."""

    def validate_key(self) -> None:
        """Require a valid Fernet application encryption key."""
        try:
            Fernet(self.get_encryption_key())
        except ValueError:
            raise RuntimeError("APP_ENCRYPTION_KEY must be a valid Fernet key.") from None

    def get_encryption_key(self) -> bytes:
        """Read the application encryption key loaded from Vault."""
        return settings.APP_ENCRYPTION_KEY.encode("ascii")

    def encrypt_data(self, data: str) -> str:
        """Encrypt UTF-8 text and propagate encryption failures."""
        
        cipher = Fernet(self.get_encryption_key())
        return cipher.encrypt(data.encode("utf-8")).decode("ascii")

    def decrypt_data(self, ciphertext: str) -> str:
        """Decrypt text and propagate invalid key or ciphertext errors."""
        
        cipher = Fernet(self.get_encryption_key())
        return cipher.decrypt(ciphertext.encode("ascii")).decode("utf-8")

    def encrypt_file_data(self, file_bytes: bytes) -> bytes:
        """Encrypt the complete file content using the application key."""
        
        cipher = Fernet(self.get_encryption_key())
        return cipher.encrypt(file_bytes)

    def decrypt_file_data(self, encrypted_bytes: bytes) -> bytes:
        """Decrypt file content and verify its integrity before returning it."""
        
        cipher = Fernet(self.get_encryption_key())
        return cipher.decrypt(encrypted_bytes)


# Shared encryption service.
encryption_service = EncryptionService()