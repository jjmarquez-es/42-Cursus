#!/bin/bash
set -eu

: "${BACKUP_DIR:=/backups}"
: "${BACKUPS_NBR:=3}"
: "${DOCS_DIR:=/storage}"

CONFIG_FILE="$BACKUP_DIR/.backup_config.json"
if [ -f "$CONFIG_FILE" ]; then
  CONFIGURED_MAX="$(sed -n 's/.*"max_backups"[[:space:]]*:[[:space:]]*\([0-9][0-9]*\).*/\1/p' "$CONFIG_FILE" | head -n 1)"
  if [ -n "$CONFIGURED_MAX" ] && [ "$CONFIGURED_MAX" -ge 1 ] 2>/dev/null; then
    BACKUPS_NBR="$CONFIGURED_MAX"
  fi
fi

export PGPASSWORD="${DB_PASSWORD:?DB_PASSWORD must be configured}"

mkdir -p "$BACKUP_DIR"

timestamp="$(date +%Y%m%d_%H%M%S)"
tmp_file="$BACKUP_DIR/.${DB_NAME}_${timestamp}.sql.tmp"
backup_file="$BACKUP_DIR/${DB_NAME}_${timestamp}.sql"
tmp_tar="$BACKUP_DIR/.${DB_NAME}_${timestamp}.tar.gz.tmp"
tar_file="$BACKUP_DIR/${DB_NAME}_${timestamp}.tar.gz"

echo "[$(date -Iseconds)] Starting PostgreSQL dump for ${DB_NAME}"

trap 'rm -f "$tmp_file" "$tmp_tar"' EXIT

pg_dump --host="$DB_HOST" --port="$DB_PORT" --username="$DB_USER" \
  --dbname="$DB_NAME" --format=plain --no-owner --no-privileges \
  --file="$tmp_file"

test -s "$tmp_file"

mv "$tmp_file" "$backup_file"

echo "[$(date -Iseconds)] Dump finished. Compressing..."

tar -czf "$tmp_tar" \
    -C / \
    "${backup_file#/}" \
    "${DOCS_DIR#/}"

test -s "$tmp_tar"

mv "$tmp_tar" "$tar_file"

rm -f "$backup_file"

trap - EXIT

BACKUP_COUNT=$(find "$BACKUP_DIR" -maxdepth 1 -type f \
  -name "${DB_NAME}_*.tar.gz" | wc -l | tr -d ' ')

while [ "$BACKUP_COUNT" -gt "$BACKUPS_NBR" ]; do
  OLDEST_BACKUP=$(find "$BACKUP_DIR" -maxdepth 1 -type f \
      -name "${DB_NAME}_*.tar.gz" | sort | head -n 1)

  if [ -z "$OLDEST_BACKUP" ]; then
    break
  fi

  rm -f "$OLDEST_BACKUP"
  BACKUP_COUNT=$((BACKUP_COUNT - 1))
done

echo "[$(date -Iseconds)] Backup completed: $tar_file"