#!/bin/bash
# ============================================================
#  build-macos.sh — Genera SpotifyDownloader-macOS.dmg
#  para Macs con Apple Silicon (M1 o superior)
#
#  Requisitos: Python 3.11 (python.org), PyInstaller, curl.
#  Uso:  ./scripts/build-macos.sh
# ============================================================
set -euo pipefail
cd "$(dirname "$0")/.."

FFMPEG_URL="https://github.com/eugeneware/ffmpeg-static/releases/download/b6.1.1/ffmpeg-darwin-arm64.gz"
FFMPEG_LICENSE_URL="https://github.com/eugeneware/ffmpeg-static/releases/download/b6.1.1/darwin-arm64.LICENSE"
OUT_DMG="$HOME/SpotifyDownloader-macOS.dmg"
WORK=/tmp/spotdl-build
APP="$WORK/SpotifyDownloader.app"
DMG_DIR="$WORK/dmg"

echo "== 1/6 Compilando binario (PyInstaller onefile) =="
python3 -m PyInstaller --clean --name SpotifyDownloader --onefile \
    --hidden-import certifi \
    --collect-all spotdl --collect-all pykakasi \
    --collect-data ytmusicapi --collect-all curl_cffi \
    --collect-all spotapi --collect-all spotipy main.py

echo "== 2/6 Descargando ffmpeg estático arm64 =="
mkdir -p "$WORK"
if [ ! -x "$WORK/ffmpeg" ]; then
    curl -sL -o "$WORK/ffmpeg.gz" "$FFMPEG_URL"
    gunzip -f "$WORK/ffmpeg.gz"
    chmod +x "$WORK/ffmpeg"
fi
curl -sL -o "$WORK/LICENSE-ffmpeg.txt" "$FFMPEG_LICENSE_URL" || true

echo "== 3/6 Montando el .app =="
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
if [ ! -f "$APP/Contents/Info.plist" ]; then
    cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>Spotify Downloader</string>
    <key>CFBundleDisplayName</key>
    <string>Spotify Downloader</string>
    <key>CFBundleIdentifier</key>
    <string>com.casa.spotifydownloader</string>
    <key>CFBundleVersion</key>
    <string>1.0</string>
    <key>CFBundleShortVersionString</key>
    <string>1.0</string>
    <key>CFBundleExecutable</key>
    <string>SpotifyDownloader</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>LSMinimumSystemVersion</key>
    <string>11.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
</dict>
</plist>
PLIST
fi
cp dist/SpotifyDownloader "$APP/Contents/MacOS/SpotifyDownloader"
cp "$WORK/ffmpeg" "$APP/Contents/MacOS/ffmpeg"
chmod +x "$APP/Contents/MacOS/SpotifyDownloader" "$APP/Contents/MacOS/ffmpeg"

echo "== 4/6 Añadiendo instrucciones y licencia =="
mkdir -p "$DMG_DIR"
rm -rf "$DMG_DIR/SpotifyDownloader.app"
cp -R "$APP" "$DMG_DIR/"
cp "$WORK/LICENSE-ffmpeg.txt" "$DMG_DIR/" 2>/dev/null || true
cat > "$DMG_DIR/LEEME.txt" <<'TXT'
Spotify Downloader (macOS)
==========================

1. Arrastra "SpotifyDownloader" a la carpeta Aplicaciones.
2. La primera vez, ábrela con clic derecho > Abrir (macOS la bloqueará
   por no estar firmada con una cuenta de desarrollador de Apple).
   Si dice que está "dañada", abre la Terminal y ejecuta:
       xattr -cr /Applications/SpotifyDownloader.app
3. Pega la URL de tu playlist de Spotify y pulsa Descargar.

Dependencias:
- spotdl y yt-dlp: incluidos dentro de la app.
- ffmpeg: incluido dentro de la app (no hace falta instalarlo).
- deno: la app lo descarga sola la primera vez que hace falta
  (necesita conexión a internet, igual que para descargar la música).

Los MP3 se guardan en la carpeta que elijas. Si vuelves a descargar
la misma playlist, se saltan las canciones que ya existen y solo se
bajan las que faltan.

ffmpeg incluido: binario estático de ffmpeg-static (GPL).
Licencia en LICENSE-ffmpeg.txt.
TXT

echo "== 5/6 Creando DMG =="
rm -f "$OUT_DMG"
hdiutil create -srcfolder "$DMG_DIR" -volname "Spotify Downloader" \
    -fs HFS+ -format UDZO "$OUT_DMG"

echo "== 6/6 Listo =="
ls -lh "$OUT_DMG"
shasum -a 256 "$OUT_DMG"
echo
echo "Subir a GitHub:"
echo "  gh release upload v1.0.0 \"$OUT_DMG\" --repo perik1979-afk/spotify-downloader"
