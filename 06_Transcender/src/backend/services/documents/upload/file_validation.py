"""Validate document extensions against their detected MIME types."""

from pathlib import Path

import magic
from fastapi import HTTPException, status

from services.core.config import settings


def validate_file_type(file_path: str, original_filename: str) -> str:
    """Reject unsupported formats or extension/content mismatches."""

    extension = Path(original_filename).suffix.lower()
    expected_mimes = settings.MIMES_BY_EXTENSION.get(extension)

    if expected_mimes is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="File extension not allowed.",
        )

    actual_mime = magic.from_file(file_path, mime=True)

    if actual_mime not in settings.ALLOWED_MIMES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="File content type not allowed.",
        )

    if actual_mime not in expected_mimes:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="The file extension does not match its actual content type.",
        )

    return actual_mime