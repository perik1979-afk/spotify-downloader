#!/bin/bash
# ============================================================
#  build-linux.sh — Genera SpotifyDownloader-Linux.tar.gz
#  para Linux x86_64 (64 bits)
#
#  Requisitos: Python 3.10+, PyInstaller, curl, tar, tkinter.
#  Uso:  ./scripts/build-linux.sh
# ============================================================
set -euo pipefail
cd "$(dirname "$0")/.."

FFMPEG_URL="https://github.com/eugeneware/ffmpeg-static/releases/download/b6.1.1/ffmpeg-linux-x64.gz"
FFMPEG_LICENSE_URL="https://github.com/eugeneware/ffmpeg-static/releases/download/b6.1.1/linux-x64.LICENSE"
WORK=/tmp/spotdl-build-linux
OUT_TGZ="dist/SpotifyDownloader-Linux.tar.gz"

echo "== 1/4 Compilando (PyInstaller onedir) =="
python3 -m PyInstaller --clean --name SpotifyDownloader --onedir \
    --hidden-import certifi \
    --collect-all spotdl --collect-all pykakasi \
    --collect-data ytmusicapi --collect-all curl_cffi \
    --collect-all spotapi --collect-all spotipy main.py

echo "== 2/4 Descargando ffmpeg estático x64 =="
mkdir -p "$WORK"
if [ ! -x "$WORK/ffmpeg" ]; then
    curl -sL -o "$WORK/ffmpeg.gz" "$FFMPEG_URL"
    gunzip -f "$WORK/ffmpeg.gz"
    chmod +x "$WORK/ffmpeg"
fi
cp "$WORK/ffmpeg" dist/SpotifyDownloader/ffmpeg
chmod +x dist/SpotifyDownloader/ffmpeg
curl -sL -o dist/SpotifyDownloader/LICENSE-ffmpeg.txt "$FFMPEG_LICENSE_URL" || true

echo "== 3/4 Añadiendo instrucciones =="
cat > dist/SpotifyDownloader/LEEME.txt <<'TXT'
Spotify Downloader (Linux)
==========================

1. Extrae el archivo:
     tar -xzf SpotifyDownloader-Linux.tar.gz
2. Entra en la carpeta y ejecuta la app:
     cd SpotifyDownloader
     ./SpotifyDownloader
   (si no arranca, dale permisos primero:  chmod +x SpotifyDownloader)
3. Pega la URL de tu playlist de Spotify y pulsa Descargar.

Dependencias:
- spotdl y yt-dlp: incluidos dentro del paquete.
- ffmpeg: incluido dentro del paquete (no hace falta instalarlo).
- deno: la app lo descarga sola la primera vez que hace falta
  (necesita conexión a internet, igual que para descargar la música).

Los MP3 se guardan en la carpeta que elijas. Si vuelves a descargar
la misma playlist, se saltan las canciones que ya existen y solo se
bajan las que faltan.

Requisitos: Linux x86_64 (64 bits) con glibc 2.35 o superior:
Ubuntu 22.04+, Debian 12+, Fedora 36+, Linux Mint 21+...
Hace falta entorno gráfico (X11 o Wayland con XWayland).

ffmpeg incluido: binario estático de ffmpeg-static (GPL).
Licencia en LICENSE-ffmpeg.txt.
TXT

echo "== 4/4 Empaquetando tar.gz =="
tar -C dist -czf "$OUT_TGZ" SpotifyDownloader
ls -lh "$OUT_TGZ"
sha256sum "$OUT_TGZ" 2>/dev/null || shasum -a 256 "$OUT_TGZ"
