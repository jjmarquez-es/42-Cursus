#!/bin/bash

# Detect failures anywhere in a pipeline.
# Other operations use explicit error checks.
set -o pipefail

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# Configuration file: shell variable assignments, without operational commands.
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)" || exit 1
ENV_FILE="$SCRIPT_DIR/../../.env"

if [ ! -f "$ENV_FILE" ] || [ ! -r "$ENV_FILE" ]; then
    echo -e "${RED}Error: Configuration file missing or unreadable: $ENV_FILE${NC}" >&2
    exit 1
fi

if ! bash -n "$ENV_FILE"; then
    echo -e "${RED}Error: Invalid syntax in $ENV_FILE${NC}" >&2
    exit 1
fi

# Require the encryption key to be provided by this configuration file.
unset APP_ENCRYPTION_KEY

set -a
if ! source "$ENV_FILE"; then
    set +a
    echo -e "${RED}Error: Could not load configuration from $ENV_FILE${NC}" >&2
    exit 1
fi
set +a

export VAULT_TOKEN

VAULT_CONTAINER_ADDR="http://127.0.0.1:8200"
VAULT_CONTAINER="IO_moon_vault"
APP_ENCRYPTION_KEY_PATH="secret/IO_moon/encryption"

# Validate mandatory configuration before writing any secrets.
REQUIRED_VARS=(
    VAULT_TOKEN
    APP_ENCRYPTION_KEY
    DB_HOST DB_PORT DB_NAME DB_USER DB_PASSWORD
    BOOTSTRAP_ADMIN_EMAIL
    BOOTSTRAP_ADMIN_PASSWORD
    BOOTSTRAP_ADMIN_FULL_NAME
    PUBLIC_API_KEY
    FRONTEND_ORIGIN
    JWT_SECRET_KEY TWO_FACTOR_SECRET_KEY
    SMTP_SERVER SMTP_PORT
    ACTIVE_PROVIDER
    LITELLM_BASE_URL LITELLM_API_KEY LITELLM_MODEL
    REMOTE_LITELLM_API_KEY
)

for var in "${REQUIRED_VARS[@]}"; do
    if [ -z "${!var}" ]; then
        echo -e "${RED}Error: $var is not set or is empty.${NC}" >&2
        exit 1
    fi
done

if [ "$ACTIVE_PROVIDER" != "litellm" ]; then
    echo -e "${RED}Error: ACTIVE_PROVIDER must be litellm in this release.${NC}" >&2
    exit 1
fi

# Check the expected format of a Fernet key.
if ! [[ "$APP_ENCRYPTION_KEY" =~ ^[A-Za-z0-9_-]{43}=$ ]]; then
    echo -e "${RED}Error: APP_ENCRYPTION_KEY must be a URL-safe Base64 Fernet key.${NC}" >&2
    exit 1
fi

if ! command -v docker >/dev/null 2>&1; then
    echo -e "${RED}Error: Docker is not available.${NC}" >&2
    exit 1
fi

echo -e "${YELLOW}Waiting for Vault to become available...${NC}"

attempt=0
max_attempts=10

until docker exec \
    -e "VAULT_ADDR=$VAULT_CONTAINER_ADDR" \
    "$VAULT_CONTAINER" vault status >/dev/null 2>&1; do

    if [ "$attempt" -ge "$max_attempts" ]; then
        echo -e "${RED}Error: Vault is not ready or cannot be reached through Docker.${NC}" >&2
        exit 1
    fi

    echo -e "${YELLOW}Vault is not ready. Retrying in 2 seconds...${NC}"
    sleep 2
    attempt=$((attempt + 1))
done

write_secret() {
    local path="$1"
    shift

    if ! docker exec \
        -e "VAULT_ADDR=$VAULT_CONTAINER_ADDR" \
        -e "VAULT_TOKEN=$VAULT_TOKEN" \
        "$VAULT_CONTAINER" \
        vault kv put "$path" "$@"; then

        echo -e "${RED}Error: Could not write secret: $path${NC}" >&2
        return 1
    fi

    return 0
}

ensure_encryption_key() {
    local stored_key
    local key_created=false

    # CAS=0 permits creation only; an existing key is never overwritten.
    # Failure does not prove that the secret exists or is absent.
    if printf '%s' "$APP_ENCRYPTION_KEY" | docker exec -i \
        -e "VAULT_ADDR=$VAULT_CONTAINER_ADDR" \
        -e "VAULT_TOKEN=$VAULT_TOKEN" \
        "$VAULT_CONTAINER" \
        vault kv put -cas=0 "$APP_ENCRYPTION_KEY_PATH" \
        APP_ENCRYPTION_KEY=- >/dev/null 2>&1; then

        key_created=true
    fi

    # Always read back the key, whether creation succeeded or failed.
    if ! stored_key=$(docker exec \
        -e "VAULT_ADDR=$VAULT_CONTAINER_ADDR" \
        -e "VAULT_TOKEN=$VAULT_TOKEN" \
        "$VAULT_CONTAINER" \
        vault kv get -field=APP_ENCRYPTION_KEY \
        "$APP_ENCRYPTION_KEY_PATH" 2>/dev/null); then

        if [ "$key_created" = true ]; then
            echo -e "${RED}Error: The encryption secret was created but could not be read back. Provisioning stopped.${NC}" >&2
        else
            echo -e "${RED}Error: Could not create or read the encryption secret. Check Vault access, connectivity and secret state. Absence was not assumed.${NC}" >&2
        fi

        return 1
    fi

    if [ "$stored_key" != "$APP_ENCRYPTION_KEY" ]; then
        echo -e "${RED}Error: APP_ENCRYPTION_KEY does not match Vault. The stored key was not overwritten.${NC}" >&2
        return 1
    fi

    if [ "$key_created" = true ]; then
        echo -e "${GREEN}Encryption key provisioned and verified.${NC}"
    else
        echo -e "${GREEN}Encryption key matches. Preserved without changes.${NC}"
    fi

    return 0
}

# Stop before updating other secrets if the encryption key cannot be verified.
ensure_encryption_key || exit 1

echo -e "${YELLOW}Provisioning secrets in Vault...${NC}"

write_secret secret/IO_moon/database \
    POSTGRES_HOST="$DB_HOST" \
    POSTGRES_PORT="$DB_PORT" \
    POSTGRES_DB="$DB_NAME" \
    POSTGRES_USER="$DB_USER" \
    POSTGRES_PASSWORD="$DB_PASSWORD" || exit 1

write_secret secret/IO_moon/auth \
    BOOTSTRAP_ADMIN_EMAIL="$BOOTSTRAP_ADMIN_EMAIL" \
    BOOTSTRAP_ADMIN_PASSWORD="$BOOTSTRAP_ADMIN_PASSWORD" \
    BOOTSTRAP_ADMIN_FULL_NAME="$BOOTSTRAP_ADMIN_FULL_NAME" \
    TWO_FACTOR_SECRET_KEY="$TWO_FACTOR_SECRET_KEY" \
    JWT_SECRET_KEY="$JWT_SECRET_KEY" || exit 1

# Preserve the existing OAuth provisioning; its review remains deferred.
write_secret secret/IO_moon/oauth \
    GOOGLE_CLIENT_ID="${GOOGLE_CLIENT_ID:-}" \
    GOOGLE_CLIENT_SECRET="${GOOGLE_CLIENT_SECRET:-}" \
    GOOGLE_REDIRECT_URI="${GOOGLE_REDIRECT_URI:-}" \
    GOOGLE_LINK_REDIRECT_URI="${GOOGLE_LINK_REDIRECT_URI:-}" \
    FRONTEND_ORIGIN="$FRONTEND_ORIGIN" || exit 1

write_secret secret/IO_moon/api_keys \
    PUBLIC_API_KEY="$PUBLIC_API_KEY" || exit 1

write_secret secret/IO_moon/ai \
    ACTIVE_PROVIDER="$ACTIVE_PROVIDER" \
    LITELLM_BASE_URL="$LITELLM_BASE_URL" \
    LITELLM_API_KEY="$LITELLM_API_KEY" \
    LITELLM_MODEL="$LITELLM_MODEL" \
    REMOTE_LITELLM_API_KEY="$REMOTE_LITELLM_API_KEY" || exit 1

write_secret secret/IO_moon/notifications \
    TELEGRAM_BOT_TOKEN="${TELEGRAM_BOT_TOKEN:-}" \
    TELEGRAM_CHAT_ID="${TELEGRAM_CHAT_ID:-}" \
    SMTP_SERVER="$SMTP_SERVER" \
    SMTP_PORT="$SMTP_PORT" || exit 1

echo -e "${GREEN}All required secrets were provisioned successfully.${NC}"