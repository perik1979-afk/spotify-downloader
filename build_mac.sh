#!/bin/bash
# build_mac.sh
# Construye una app autónoma para Mac (.app)
# Uso: bash build_mac.sh

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_NAME="SpotifyDownloader"
DIST_DIR="$SCRIPT_DIR/dist_mac"

echo "🍎 Construyendo app para Mac..."
echo ""

# Crear directorio de salida
rm -rf "$DIST_DIR"
mkdir -p "$DIST_DIR"

# Instalar PyInstaller si falta
if ! command -v pyinstaller &> /dev/null && ! python3 -m pyinstaller --version &> /dev/null; then
    echo "📦 Instalando PyInstaller..."
    pip3 install pyinstaller
fi

# Construir la app
echo "🔨 Compilando con PyInstaller..."
cd "$SCRIPT_DIR"

pyinstaller \
    --name="$APP_NAME" \
    --windowed \
    --onefile \
    --add-data "main.py:." \
    --icon="" \
    --clean \
    --noconfirm \
    main.py

# Mover al directorio de dist
if [ -d "$DIST_DIR" ]; then
    rm -rf "$DIST_DIR"
fi
mkdir -p "$DIST_DIR"

# PyInstaller crea dist/ con el ejecutable
if [ -f "dist/$APP_NAME" ]; then
    cp "dist/$APP_NAME" "$DIST_DIR/"
    chmod +x "$DIST_DIR/$APP_NAME"
    echo ""
    echo "✅ ¡Listo!"
    echo "   Archivo: $DIST_DIR/$APP_NAME"
    echo "   Para crear .app real:"
    echo "   mv \"$DIST_DIR/$APP_NAME\" \"$APP_NAME.app/Contents/MacOS/$APP_NAME\""
    echo ""
    echo "   O usa: open \"$DIST_DIR/$APP_NAME\""
else
    echo "❌ Error: no se encontró el ejecutable en dist/"
    ls -la dist/ 2>/dev/null || true
fi
