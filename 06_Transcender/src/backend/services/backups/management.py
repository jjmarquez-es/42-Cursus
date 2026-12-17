"""Application service for backup listing, creation, download, deletion, and retention (S-03).

Integración con notificaciones Telegram al administrador.
"""

import logging
from pathlib import Path

from fastapi import HTTPException, status

from infra.backups.backup_storage import (
    BackupExecutionError,
    InvalidBackupFilenameError,
    backup_storage,
)
from services.backups.contracts import (
    BackupConfigResponse,
    BackupCreateResponse,
    BackupItemResponse,
    BackupListResponse,
    UpdateBackupConfigRequest,
)

# Importar notificaciones
try:
    from services.notifications.notification import NotificationService
except ImportError:
    # Fallback si no se puede importar
    class _FallbackNotificationService:
        @staticmethod
        def notify_backup_created_telegram_sync(backup_name: str, backup_size_mb: float) -> bool:
            return False
    
    NotificationService = _FallbackNotificationService


logger = logging.getLogger(__name__)


class BackupManagement:
    """Coordinate administrative backup operations with Telegram notifications."""

    @staticmethod
    def list_backups() -> BackupListResponse:
        """List stored backup archives and the current retention limit."""
        try:
            items, max_backups = backup_storage.list_backups()
            return BackupListResponse(
                items=[
                    BackupItemResponse(
                        filename=item.filename,
                        created_at=item.created_at,
                        size_bytes=item.size_bytes,
                    )
                    for item in items
                ],
                max_backups=max_backups,
            )
        except Exception as exc:
            logger.exception("Could not list backup archives.")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not list stored backups.",
            ) from exc

    @staticmethod
    def create_backup() -> BackupCreateResponse:
        """Run a manual backup and enforce retention rotation."""
        try:
            created = backup_storage.create_backup()
            
            # Notificar Telegram tras creación de backup
            if NotificationService.notify_backup_created_telegram_sync(
                backup_name=created.filename,
                backup_size_mb=created.size_bytes / (1024 * 1024),
            ):
                logger.info(f"Telegram notification sent for backup: {created.filename}")
            
            return BackupCreateResponse(
                filename=created.filename,
                created_at=created.created_at,
                size_bytes=created.size_bytes,
            )
        except BackupExecutionError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=str(exc),
            ) from exc
        except Exception as exc:
            logger.exception("Unexpected error creating backup archive.")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unexpected error while creating the backup.",
            ) from exc

    @staticmethod
    def get_backup_download_path(filename: str) -> Path:
        """Resolve and validate the filesystem path of a backup archive for download."""
        try:
            return backup_storage.get_backup_path(filename)
        except InvalidBackupFilenameError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Backup file not found.",
            ) from exc

    @staticmethod
    def delete_backup(filename: str) -> None:
        """Delete a stored backup archive safely."""
        try:
            backup_storage.delete_backup(filename)
            
            # Notificar Telegram tras borrado de backup
            if NotificationService.notify_backup_deleted_telegram_sync(backup_name=filename):
                logger.info(f"Telegram notification sent for deleted backup: {filename}")
        
        except InvalidBackupFilenameError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Backup file not found.",
            ) from exc
        except Exception as exc:
            logger.exception("Unexpected error deleting backup archive %s.", filename)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not delete the backup file.",
            ) from exc

    @staticmethod
    def update_config(data: UpdateBackupConfigRequest) -> BackupConfigResponse:
        """Update the retention limit and rotate excess backups."""
        try:
            max_backups, deleted_count = backup_storage.update_max_backups(data.max_backups)
            
            # Notificar Telegram si se eliminaron backups por rotación
            if deleted_count > 0:
                NotificationService.notify_admin_event_telegram_sync(
                    title="🔄 Rotación de Backups",
                    detail=f"Se eliminaron {deleted_count} backup(s) antiguo(s) para cumplir con el límite de retención.",
                    actor_email=None,
                )
            
            return BackupConfigResponse(
                max_backups=max_backups,
                deleted_count=deleted_count,
            )
        except Exception as exc:
            logger.exception("Could not update backup retention configuration.")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not update backup configuration.",
            ) from exc
