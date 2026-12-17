"""Filesystem, pg_dump, and retention adapter for PostgreSQL and storage backups."""

import json
import logging
import os
import re
import subprocess
import tarfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

from services.core.config import settings


logger = logging.getLogger(__name__)

_BACKUP_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.tar\.gz$")
_CONFIG_FILENAME = ".backup_config.json"


class InvalidBackupFilenameError(ValueError):
    """Raised when a requested backup filename fails safety validation."""


class BackupExecutionError(RuntimeError):
    """Raised when creating a backup archive fails."""


@dataclass(frozen=True)
class BackupFileMetadata:
    """Metadata describing a stored backup archive."""

    filename: str
    created_at: datetime
    size_bytes: int


class BackupStorage:
    """Manage backup archives, retention settings, and pg_dump execution."""

    def __init__(self) -> None:
        self._lock = Lock()

    def _backup_dir(self) -> Path:
        backup_dir = Path(settings.BACKUP_DIR)
        backup_dir.mkdir(parents=True, exist_ok=True)
        return backup_dir

    def _config_path(self) -> Path:
        return self._backup_dir() / _CONFIG_FILENAME

    def _resolve_safe_backup_path(self, filename: str) -> Path:
        """Validate a backup filename and ensure it stays inside the backup directory."""
        if not filename or not _BACKUP_FILENAME_RE.fullmatch(filename) or ".." in filename:
            raise InvalidBackupFilenameError("Invalid backup filename.")

        backup_dir = self._backup_dir().resolve()
        candidate = (backup_dir / filename).resolve()
        if candidate.parent != backup_dir:
            raise InvalidBackupFilenameError("Invalid backup filename.")

        return candidate

    def _list_archive_paths(self) -> list[Path]:
        """Return stored .tar.gz archives ordered from newest to oldest."""
        backup_dir = self._backup_dir()
        archives = [
            entry
            for entry in backup_dir.iterdir()
            if entry.is_file()
            and not entry.name.startswith(".")
            and entry.name.endswith(".tar.gz")
        ]
        archives.sort(key=lambda item: (item.stat().st_mtime, item.name), reverse=True)
        return archives

    def _build_metadata(self, path: Path) -> BackupFileMetadata:
        stat_result = path.stat()
        return BackupFileMetadata(
            filename=path.name,
            created_at=datetime.fromtimestamp(stat_result.st_mtime, tz=timezone.utc),
            size_bytes=stat_result.st_size,
        )

    def get_max_backups(self) -> int:
        """Read the persisted retention limit or fall back to the configured default."""
        config_path = self._config_path()
        if config_path.is_file():
            try:
                raw = json.loads(config_path.read_text(encoding="utf-8"))
                value = int(raw.get("max_backups", settings.DEFAULT_MAX_BACKUPS))
                if 1 <= value <= 100:
                    return value
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                logger.warning("Could not parse backup config at %s; using default.", config_path)
        return settings.DEFAULT_MAX_BACKUPS

    def _write_max_backups(self, max_backups: int) -> None:
        """Persist the retention limit atomically for both the backend and cron script."""
        config_path = self._config_path()
        tmp_path = config_path.with_suffix(".json.tmp")
        payload = json.dumps({"max_backups": max_backups}, indent=2) + "\n"
        tmp_path.write_text(payload, encoding="utf-8")
        os.replace(tmp_path, config_path)

    def _rotate_unlocked(self, max_backups: int) -> int:
        """Delete oldest backup archives exceeding the configured retention count."""
        archives = self._list_archive_paths()
        excess = archives[max_backups:]
        deleted = 0
        for archive in excess:
            try:
                archive.unlink()
                deleted += 1
            except FileNotFoundError:
                continue
        return deleted

    def list_backups(self) -> tuple[list[BackupFileMetadata], int]:
        """Return all stored backup archives and the active retention limit."""
        with self._lock:
            max_backups = self.get_max_backups()
            items = [self._build_metadata(path) for path in self._list_archive_paths()]
            return items, max_backups

    def get_backup_path(self, filename: str) -> Path:
        """Return the validated path of an existing backup archive."""
        path = self._resolve_safe_backup_path(filename)
        if not path.is_file():
            raise FileNotFoundError(filename)
        return path

    def delete_backup(self, filename: str) -> None:
        """Delete an existing backup archive safely."""
        with self._lock:
            path = self._resolve_safe_backup_path(filename)
            if not path.is_file():
                raise FileNotFoundError(filename)
            path.unlink()

    def update_max_backups(self, max_backups: int) -> tuple[int, int]:
        """Persist a new retention limit and immediately rotate excess backups."""
        with self._lock:
            self._write_max_backups(max_backups)
            deleted_count = self._rotate_unlocked(max_backups)
            return max_backups, deleted_count

    def create_backup(self) -> BackupFileMetadata:
        """Run pg_dump, package SQL and storage into a .tar.gz archive, and rotate."""
        with self._lock:
            backup_dir = self._backup_dir()
            db_name = settings.DB_NAME
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            base_name = f"{db_name}_{timestamp}"

            tmp_sql_path = backup_dir / f".{base_name}.sql.tmp"
            tmp_tar_path = backup_dir / f".{base_name}.tar.gz.tmp"
            final_tar_path = backup_dir / f"{base_name}.tar.gz"

            # Avoid overwriting if two backups are triggered within the same second.
            suffix = 1
            while final_tar_path.exists():
                base_name = f"{db_name}_{timestamp}_{suffix}"
                tmp_sql_path = backup_dir / f".{base_name}.sql.tmp"
                tmp_tar_path = backup_dir / f".{base_name}.tar.gz.tmp"
                final_tar_path = backup_dir / f"{base_name}.tar.gz"
                suffix += 1

            env = os.environ.copy()
            env["PGPASSWORD"] = settings.DB_PASSWORD

            cmd = [
                "pg_dump",
                f"--host={settings.DB_HOST}",
                f"--port={settings.DB_PORT}",
                f"--username={settings.DB_USER}",
                f"--dbname={db_name}",
                "--format=plain",
                "--no-owner",
                "--no-privileges",
                f"--file={tmp_sql_path}",
            ]

            try:
                try:
                    result = subprocess.run(
                        cmd,
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=300,
                        check=False,
                    )
                except FileNotFoundError as exc:
                    raise BackupExecutionError(
                        "pg_dump is not installed in the backend container. Rebuild the backend image."
                    ) from exc
                except subprocess.TimeoutExpired as exc:
                    raise BackupExecutionError("PostgreSQL dump timed out.") from exc

                if result.returncode != 0:
                    stderr = (result.stderr or "").strip()
                    logger.error("pg_dump failed (code=%s): %s", result.returncode, stderr)
                    raise BackupExecutionError("PostgreSQL dump failed.")

                if not tmp_sql_path.is_file() or tmp_sql_path.stat().st_size == 0:
                    raise BackupExecutionError("PostgreSQL dump produced an empty file.")

                storage_dir = Path(settings.BACKUP_STORAGE_DIR)
                with tarfile.open(tmp_tar_path, "w:gz") as archive:
                    archive.add(tmp_sql_path, arcname=f"backups/{base_name}.sql")
                    if storage_dir.exists():
                        archive.add(storage_dir, arcname="storage")

                if not tmp_tar_path.is_file() or tmp_tar_path.stat().st_size == 0:
                    raise BackupExecutionError("Backup archive compression failed.")

                os.replace(tmp_tar_path, final_tar_path)
                metadata = self._build_metadata(final_tar_path)
                self._rotate_unlocked(self.get_max_backups())
                return metadata
            finally:
                for temp_file in (tmp_sql_path, tmp_tar_path):
                    if temp_file.exists():
                        try:
                            temp_file.unlink()
                        except OSError:
                            logger.warning("Could not remove temporary backup file: %s", temp_file)


backup_storage = BackupStorage()
