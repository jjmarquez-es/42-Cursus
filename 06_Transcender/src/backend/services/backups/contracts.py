"""Request and response contracts for backup administration endpoints."""

from datetime import datetime

from pydantic import BaseModel, Field


class BackupItemResponse(BaseModel):
    """Metadata for a single stored backup archive."""

    filename: str
    created_at: datetime
    size_bytes: int


class BackupListResponse(BaseModel):
    """List of stored backup archives and the active retention limit."""

    items: list[BackupItemResponse]
    max_backups: int


class BackupCreateResponse(BaseModel):
    """Result returned after creating a manual backup archive."""

    filename: str
    created_at: datetime
    size_bytes: int


class UpdateBackupConfigRequest(BaseModel):
    """Configuration update for the maximum number of retained backups."""

    max_backups: int = Field(ge=1, le=100, description="Maximum number of backup archives to retain.")


class BackupConfigResponse(BaseModel):
    """Result returned after updating backup retention settings."""

    max_backups: int
    deleted_count: int
