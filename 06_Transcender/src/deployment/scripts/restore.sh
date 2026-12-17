#!/bin/sh

# Disaster Recovery

set -eu

cd "$(dirname "$0")/../.."

# Refuse recovery if the original installation key is not available locally.

ENV_FILE="$(pwd)/.env"

if [ ! -r "$ENV_FILE" ]; then
    echo "Error: $ENV_FILE is missing or unreadable; restore the original installation configuration first." >&2
    exit 1
fi

APP_ENCRYPTION_KEY=$(sed -n \
    's/^[[:space:]]*APP_ENCRYPTION_KEY[[:space:]]*=[[:space:]]*//p' \
    "$ENV_FILE" | head -n 1 | tr -d '"')

if ! printf '%s\n' "$APP_ENCRYPTION_KEY" |
    grep -Eq '^[A-Za-z0-9_-]{43}=$'; then

    echo "Error: APP_ENCRYPTION_KEY is missing or invalid in $ENV_FILE." >&2
    echo "Restore the original installation key." >&2
    exit 1
fi

# Validate backup file
if [ "$#" -ne 1 ] || [ ! -f "$1" ]; then
    echo "Usage: $0 <backup.tar.gz>" >&2
    exit 1
fi

BACKUP_FILE="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
BACKUP_NAME="$(basename "$BACKUP_FILE")"

# Read PostgreSQL config
DB_USER=$(docker compose exec -T db printenv POSTGRES_USER)
DB_NAME=$(docker compose exec -T db printenv POSTGRES_DB)

ARCHIVE="/backups/$BACKUP_NAME"

if [ -z "$DB_USER" ] || [ -z "$DB_NAME" ]; then
    echo "Error: Could not retrieve PostgreSQL configuration."
    exit 1
fi

ARCHIVE_BASE="${BACKUP_NAME%.tar.gz}"
SQL_MEMBER="backups/${ARCHIVE_BASE}.sql"

echo "Database: $DB_NAME"
echo "User: $DB_USER"

echo "WARNING: This operation will replace all current database data."
printf "Type RESTORE to continue: "
read answer

if [ "$answer" != "RESTORE" ]; then
    echo "Restoration cancelled."
    exit 0
fi

echo "Starting restoration..."

docker compose exec -T backup test -f "$ARCHIVE"

echo "Checking backup integrity..."

docker compose exec -T backup sh -ec '
    archive="$1"
    sql_member="$2"

    contents=$(tar -tzf "$archive")

    echo "$contents" | grep -Fxq "$sql_member" || {
        echo "ERROR: SQL dump not found in archive."
        exit 1
    }

    echo "$contents" | grep -Eq "^storage/?$|^storage/" || {
        echo "ERROR: Storage directory not found in archive."
        exit 1
    }

    echo "$contents" | while IFS= read -r entry; do
        case "$entry" in
            /*|../*|*/../*|*/..)
                echo "ERROR: Unsafe archive path: $entry"
                exit 1
                ;;
        esac
    done
' sh "$ARCHIVE" "$SQL_MEMBER"

echo "Backup archive validated."

# Stops backend
echo "Stopping backend..."
docker compose stop backend

docker compose exec -T backup sh -ec '
    archive="$1"

    WORKDIR=$(mktemp -d /tmp/restore.XXXXXX)
    trap "rm -rf \"$WORKDIR\"" EXIT

    # Extract only the storage directory
    tar -xzf "$archive" -C "$WORKDIR" storage

    test -d "$WORKDIR/storage"

    # Replace current documents
    find /storage -mindepth 1 -maxdepth 1 \
        -exec rm -rf -- {} +

    cp -a "$WORKDIR/storage/." /storage/

    echo "Documents restored successfully."
' sh "$ARCHIVE"

# Drops and recreates database
echo "Closing remaining database connections..."

docker compose exec -T db sh -ec '
    psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
        -c "SELECT pg_terminate_backend(pid)
            FROM pg_stat_activity
            WHERE datname = current_database()
            AND pid <> pg_backend_pid();"

    dropdb -U "$POSTGRES_USER" --if-exists "$POSTGRES_DB"
    createdb -U "$POSTGRES_USER" "$POSTGRES_DB"
'

# Imports SQL dump
echo "Importing backup..."

docker compose exec -T backup \
    tar -xOzf "$ARCHIVE" "$SQL_MEMBER" \
    | docker compose exec -T db sh -c \
        'exec psql -v ON_ERROR_STOP=1 \
        -U "$POSTGRES_USER" \
        -d "$POSTGRES_DB"'

# Restarts backend
echo "Restarting backend..."
docker compose start backend

echo "Restoration completed successfully."