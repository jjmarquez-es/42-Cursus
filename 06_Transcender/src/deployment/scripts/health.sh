#!/bin/bash

# ==============================================================================
# Script de Health Check Global de Infraestructura
# ==============================================================================

echo "🩺 Iniciando chequeo de salud del sistema..."

# 1. Comprobar contenedores de Docker
echo -n "Contenedor de BD (PostgreSQL): "
if [ "$(docker inspect -f '{{.State.Running}}' IO_moon_db 2>/dev/null)" == "true" ]; then
    echo "🟢 OK"
else
    echo "🔴 CAÍDO"
fi

echo -n "Contenedor Backend (FastAPI): "
if [ "$(docker inspect -f '{{.State.Running}}' IO_moon_backend 2>/dev/null)" == "true" ]; then
    echo "🟢 OK"
else
    echo "🔴 CAÍDO"
fi

echo -n "Contenedor Proxy (Nginx): "
if [ "$(docker inspect -f '{{.State.Running}}' IO_moon_nginx 2>/dev/null)" == "true" ]; then
    echo "🟢 OK"
else
    echo "🔴 CAÍDO"
fi

# 2. Comprobar conectividad API a través del proxy HTTPS
echo -n "Endpoint /api/healthy_system/live vía Nginx: "
HTTP_STATUS=$(curl -s -o /dev/null -w "%{http_code}" -k https://localhost/api/healthy_system/live)

if [ "$HTTP_STATUS" == "200" ]; then
    echo "🟢 OK (200)"
else
    echo "🔴 FALLO (Código HTTP: $HTTP_STATUS)"
fi