#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

CONFIG_FILE="$SCRIPT_DIR/tailwind.config.js"
INPUT_CSS="$SCRIPT_DIR/input.css"
BUILD_CSS="$SCRIPT_DIR/tailwind.css"
DEST_DIR="$PROJECT_ROOT/frontend/css"
DEST_CSS="$DEST_DIR/tailwind.css"
LOCAL_BIN="$SCRIPT_DIR/tailwindcss-linux-x64"

EXTRA_ARGS=("$@")

mkdir -p "$DEST_DIR"

echo "⚙️  Compilando Tailwind CSS..."

if [[ -x "$LOCAL_BIN" ]]; then
    cd "$SCRIPT_DIR"
    "$LOCAL_BIN" -c "$CONFIG_FILE" -i "$INPUT_CSS" -o "$BUILD_CSS" --minify "${EXTRA_ARGS[@]}"
elif command -v tailwindcss >/dev/null 2>&1; then
    cd "$SCRIPT_DIR"
    tailwindcss -c "$CONFIG_FILE" -i "$INPUT_CSS" -o "$BUILD_CSS" --minify "${EXTRA_ARGS[@]}"
elif command -v docker >/dev/null 2>&1; then
    docker run --rm \
        -v "$PROJECT_ROOT:/work" \
        -w /work/deployment/tailwind \
        node:20-alpine \
        sh -c "npx --yes tailwindcss@3.4.17 -c tailwind.config.js -i input.css -o tailwind.css --minify ${EXTRA_ARGS[*]:-}"
else
    echo "❌ Error: No se encontró el binario '$LOCAL_BIN', ni 'tailwindcss' en PATH, ni Docker."
    exit 1
fi

cp "$BUILD_CSS" "$DEST_CSS"
rm -f "$BUILD_CSS"

echo "✅ Compilación completada y copiada en: frontend/css/tailwind.css ($(du -h "$DEST_CSS" | cut -f1))"