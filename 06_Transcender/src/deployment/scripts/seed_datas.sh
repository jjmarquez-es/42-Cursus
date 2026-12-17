#!/bin/bash

# ==============================================================================
# Script para insertar el Administrador y Usuarios Iniciales en PostgreSQL (IO_moon)
# ==============================================================================
#
# SEGURIDAD: Este script requiere ALLOW_DEV_SEED="true" para ejecutarse.
# Para evitar ejecución no autorizada en producción, descomenta la siguiente línea:
# export ALLOW_DEV_SEED=""  # Vacío = bloqueado
# ==============================================================================

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

if [ "${ALLOW_DEV_SEED:-}" != "true" ]; then
    echo -e "${RED}❌ ERROR: seed_datas.sh está bloqueado en producción.${NC}"
    echo -e "${RED}   Para ejecutarlo, establece: ALLOW_DEV_SEED=true${NC}"
    exit 1
fi

if [ -f .env ]; then
    set -a
    source .env
    set +a
elif [ -f ../../.env ]; then
    set -a
    source ../../.env
    set +a
fi

DB_CONTAINER="${DB_CONTAINER:-IO_moon_db}"
DB_USER="${DB_USER:-IO_moon_user}"
DB_NAME="${DB_NAME:-IO_moon_db}"
BACKEND_CONTAINER="${BACKEND_CONTAINER:-IO_moon_backend}"

# Contraseñas obligatorias vía argumentos o variables de entorno (sin valores por defecto)
ADMIN_EMAIL="${1:-admin@transcender.com}"
ADMIN_NAME="${2:-Administrador General}"
ADMIN_PASSWORD="${3:-${BOOTSTRAP_ADMIN_PASSWORD:?Error: ADMIN_PASSWORD o BOOTSTRAP_ADMIN_PASSWORD no definido}}"
USER_PASSWORD="${4:-${NEW_USER_PASSWORD:?Error: USER_PASSWORD o NEW_USER_PASSWORD no definido}}"

echo -e "${YELLOW}Esperando a que la base de datos (${DB_CONTAINER}) acepte conexiones...${NC}"
attempt=0
max_attempts=15
until docker exec -i "$DB_CONTAINER" pg_isready -U "$DB_USER" -d "$DB_NAME" > /dev/null 2>&1; do
    if [ "$attempt" -ge "$max_attempts" ]; then
        echo -e "${RED}Error: La base de datos no está disponible tras esperar.${NC}"
        exit 1
    fi
    sleep 2
    attempt=$((attempt + 1))
done

echo -e "${YELLOW}1. Generando hashes seguros con Argon2id (pwdlib) desde el backend...${NC}"

ADMIN_HASH=$(docker exec -i "$BACKEND_CONTAINER" python -c "from pwdlib import PasswordHash; print(PasswordHash.recommended().hash('$ADMIN_PASSWORD'))")
USER_HASH=$(docker exec -i "$BACKEND_CONTAINER" python -c "from pwdlib import PasswordHash; print(PasswordHash.recommended().hash('$USER_PASSWORD'))")

if [ -z "$ADMIN_HASH" ] || [ -z "$USER_HASH" ]; then
    echo -e "${RED}❌ Error: No se pudieron generar los hashes de contraseña con pwdlib en el contenedor backend.${NC}"
    exit 1
fi

echo -e "${YELLOW}2. Configurando Administrador y usuarios de prueba en PostgreSQL...${NC}"

docker exec -i "$DB_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" <<EOF
-- Administrador General
INSERT INTO users (
    user_id,
    email,
    hashed_password,
    full_name,
    role,
    is_active,
    created_at,
    updated_at
)
VALUES (
    gen_random_uuid(),
    '${ADMIN_EMAIL}',
    '${ADMIN_HASH}',
    '${ADMIN_NAME}',
    'ADMIN',
    TRUE,
    CURRENT_TIMESTAMP,
    CURRENT_TIMESTAMP
)
ON CONFLICT (email) DO UPDATE 
SET 
    role = 'ADMIN',
    full_name = EXCLUDED.full_name,
    is_active = TRUE,
    hashed_password = '${ADMIN_HASH}',
    updated_at = CURRENT_TIMESTAMP;

-- Usuario Gestor Documental
INSERT INTO users (
    user_id,
    email,
    hashed_password,
    full_name,
    role,
    is_active,
    created_at,
    updated_at
)
VALUES (
    gen_random_uuid(),
    'cajero@iomoon.com',
    '${USER_HASH}',
    'Cajero Central',
    'DOCUMENT_MANAGER',
    TRUE,
    CURRENT_TIMESTAMP,
    CURRENT_TIMESTAMP
)
ON CONFLICT (email) DO UPDATE
SET hashed_password = '${USER_HASH}';

-- Usuario Lector
INSERT INTO users (
    user_id,
    email,
    hashed_password,
    full_name,
    role,
    is_active,
    created_at,
    updated_at
)
VALUES (
    gen_random_uuid(),
    'auditoria@compliance.org',
    '${USER_HASH}',
    'Auditor Externo',
    'DOCUMENT_READER',
    TRUE,
    CURRENT_TIMESTAMP,
    CURRENT_TIMESTAMP
)
ON CONFLICT (email) DO UPDATE
SET hashed_password = '${USER_HASH}';

-- Usuario Estándar Inactivo
INSERT INTO users (
    user_id,
    email,
    hashed_password,
    full_name,
    role,
    is_active,
    created_at,
    updated_at
)
VALUES (
    gen_random_uuid(),
    'marta.garcia@iomoon.com',
    '${USER_HASH}',
    'Marta Soporte',
    'USER',
    FALSE,
    CURRENT_TIMESTAMP,
    CURRENT_TIMESTAMP
)
ON CONFLICT (email) DO UPDATE
SET hashed_password = '${USER_HASH}';
EOF

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ Usuarios configurados con éxito en la base de datos.${NC}"
    echo -e "${GREEN}  👑 ADMIN:    ${ADMIN_EMAIL} (Password: ${ADMIN_PASSWORD})${NC}"
    echo -e "${GREEN}  📁 MANAGER:  cajero@iomoon.com (Password: ${USER_PASSWORD})${NC}"
    echo -e "${GREEN}  👁️ READER:   auditoria@compliance.org (Password: ${USER_PASSWORD})${NC}"
    echo -e "${GREEN}  ⛔ INACTIVE: marta.garcia@iomoon.com (Password: ${USER_PASSWORD})${NC}"

    echo -e "${YELLOW}3. Sembrando datos iniciales de prueba (facturas y albaranes)...${NC}"
    docker exec -i "$BACKEND_CONTAINER" python tests/seed_test_data.py
    
    if [ $? -eq 0 ]; then
        echo -e "${GREEN}✓ Datos de prueba inyectados correctamente.${NC}"
    else
        echo -e "${RED}❌ Error al ejecutar tests/seed_test_data.py en el backend.${NC}"
        exit 1
    fi
else
    echo -e "${RED}❌ Error al insertar usuarios en PostgreSQL.${NC}"
    exit 1
fi
