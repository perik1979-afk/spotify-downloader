#!/usr/bin/env python3
"""
Spotify Playlist Downloader
Descarga canciones de una playlist de Spotify como MP3 usando YouTube Music.
Programa autónomo con GUI para Windows y Mac.
"""

import os
import sys
import subprocess
import shutil
import threading
import platform
import json
import re
import time
import urllib.request
import urllib.error
import urllib.parse
import pathlib
import hashlib
import tempfile
import socket
import ssl
import base64
import webbrowser
from pathlib import Path

try:
    import customtkinter
    from tkinter import filedialog, messagebox, ttk
except ImportError:
    print("customtkinter no encontrado. Instalando...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "customtkinter"])
    import customtkinter
    from tkinter import filedialog, messagebox, ttk

# ── Configuración ──
APP_NAME = "Spotify Downloader"
APP_VERSION = "1.0"
SYSTEM = platform.system()  # Windows, Darwin, Linux
IS_WINDOWS = SYSTEM == "Windows"
IS_MAC = SYSTEM == "Darwin"

# Flags para que subprocess no abra ventana de consola en Windows
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0

# ── Colores del tema ──
customtkinter.set_appearance_mode("dark")
customtkinter.set_default_color_theme("blue")

# En macOS, los diálogos nativos (filedialog/messagebox) necesitan que la app
# tenga foco. Al arrancar desde el binario onefile sin bundle completo, el
# primer clic puede perderse; forzar el foco al inicio lo arregla.
if IS_MAC:
    try:
        from AppKit import NSApp  # type: ignore
        if NSApp is not None:
            NSApp.activateIgnoringOtherApps_(True)
    except Exception:
        pass


# ── Configuración persistente (credenciales opcionales) ──
def _app_data_dir() -> Path:
    """Directorio de datos de la app (configuración + log)."""
    if IS_WINDOWS:
        base = os.environ.get("APPDATA") or str(Path.home())
        return Path(base) / "SpotifyDownloader"
    if IS_MAC:
        return Path.home() / "Library" / "Application Support" / "SpotifyDownloader"
    return Path(
        os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
    ) / "spotify-downloader"


def _load_config() -> dict:
    """Cargar config.json (credenciales propias opcionales)."""
    try:
        path = _app_data_dir() / "config.json"
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_config(cfg: dict) -> None:
    """Guardar config.json."""
    path = _app_data_dir() / "config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def _spotify_http_get(url: str, timeout: int = 20) -> str:
    """GET con User-Agent de navegador y certifi si está disponible."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0 Safari/537.36"
            ),
            "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
        },
    )
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        pass
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def _extract_spotify_entity(url: str):
    """Extraer (tipo, id) de una URL/URI de Spotify.

    tipo: playlist | album | track
    """
    m = re.search(
        r"open\.spotify\.com/(?:intl-[a-z-]+/)?(playlist|album|track)/([A-Za-z0-9]+)",
        url,
    )
    if m:
        return m.group(1), m.group(2)
    m = re.search(r"spotify:(playlist|album|track):([A-Za-z0-9]+)", url)
    if m:
        return m.group(1), m.group(2)
    return None, None


def _find_first_track_list(obj):
    """Buscar recursivamente la primera clave 'trackList' con una lista."""
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            value = cur.get("trackList")
            if isinstance(value, list):
                return value
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return None


def _find_embed_track_entity(obj):
    """Buscar la entidad de una canción suelta en el JSON del embed."""
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            entity = cur.get("entity")
            if (
                isinstance(entity, dict)
                and str(entity.get("uri", "")).startswith("spotify:track:")
            ):
                return entity
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return None


def _clean_spotify_text(value) -> str:
    """Normalizar texto del embed: espacios duros, cero-ancho, etc.

    Spotify separa artistas con coma + espacio duro (\\xa0) en algunos casos.
    Si no se normaliza, el nombre queda como un solo artista y la búsqueda en
    YouTube Music falla (p. ej. "Elbow,\\xa0Richard Hawley - The Fix").
    """
    text = str(value or "")
    for char in ("\u00a0", "\u202f", "\u2007", "\u2060", "\u200b"):
        text = text.replace(char, " ")
    text = text.replace("\u200e", "").replace("\u200f", "")
    return re.sub(r"\s+", " ", text).strip()


def _split_artists(value):
    """Separar artistas por comas, tolerando espacios duros o repetidos."""
    text = _clean_spotify_text(value)
    return [artist.strip() for artist in re.split(r"\s*,\s*", text) if artist.strip()]


def _get_embed_tracks(url: str):
    """Obtener las canciones vía embed público de Spotify (sin credenciales).

    Evita la API oficial y el rate limit (429 QUOTA_EXCEEDED) de la app
    compartida de spotdl. Devuelve una lista de dicts con 'title', 'artists'
    y 'uri', o None si no se pudo leer.

    Sirve para playlists, álbumes y canciones sueltas. Limitación: el embed
    de playlist/álbum muestra como máximo 100 canciones.
    """
    kind, entity_id = _extract_spotify_entity(url)
    if not kind or not entity_id:
        return None

    embed_url = f"https://open.spotify.com/embed/{kind}/{entity_id}"
    html = _spotify_http_get(embed_url)

    tracks = None
    data = None
    # 1) Página Next.js: JSON completo en __NEXT_DATA__
    m = re.search(
        r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
        html,
        re.S,
    )
    if m:
        try:
            data = json.loads(m.group(1))
            tracks = _find_first_track_list(data)
        except Exception:
            tracks = None

    # 2) Fallback: buscar el array "trackList":[...] directamente en el HTML
    if tracks is None:
        m = re.search(r'"trackList":(\[.*?\])(?=,"|}$)', html)
        if m:
            try:
                tracks = json.loads(m.group(1))
            except Exception:
                tracks = None

    # 3) Canción suelta: el embed no tiene trackList, pero sí una entidad
    if not tracks and data:
        entity = _find_embed_track_entity(data)
        if entity:
            artists = entity.get("artists") or entity.get("subtitle") or ""
            if isinstance(artists, list):
                artists = ", ".join(
                    a.get("name", "") if isinstance(a, dict) else str(a)
                    for a in artists
                )
            title = _clean_spotify_text(
                entity.get("title") or entity.get("name") or ""
            )
            if title:
                return [
                    {
                        "title": title,
                        "artists": _clean_spotify_text(artists),
                        "uri": entity.get("uri", ""),
                        "duration_ms": int(entity.get("duration") or 0),
                        "explicit": bool(entity.get("isExplicit", False)),
                    }
                ]

    if not tracks:
        return None

    result = []
    for track in tracks:
        if not isinstance(track, dict):
            continue
        title = _clean_spotify_text(
            track.get("title") or track.get("name") or ""
        )
        artists = track.get("subtitle") or track.get("artists") or ""
        if isinstance(artists, list):
            artists = ", ".join(str(a) for a in artists)
        artists = _clean_spotify_text(artists)
        if title:
            result.append(
                {
                    "title": title,
                    "artists": artists,
                    "uri": track.get("uri", ""),
                    "duration_ms": int(track.get("duration") or 0),
                    "explicit": bool(track.get("isExplicit", False)),
                }
            )
    return result or None


def _write_spotdl_file(tracks, path: Path) -> int:
    """Escribir un fichero .spotdl con las canciones ya resueltas.

    spotdl carga los objetos Song directamente de este JSON y busca cada una
    en YouTube Music, sin consultar la API de Spotify (evita spotapi/curl_cffi
    y el rate limit 429). Devuelve el número de canciones escritas.
    """
    songs = []
    total = len(tracks)
    for index, track in enumerate(tracks):
        uri = track.get("uri", "")
        song_id = uri.rsplit(":", 1)[-1] if uri else ""
        artists = _split_artists(track.get("artists"))
        if not artists:
            artists = ["Desconocido"]
        artists_str = ", ".join(artists)
        title = _clean_spotify_text(track.get("title"))
        duration = round((track.get("duration_ms") or 0) / 1000)
        songs.append(
            {
                "name": title,
                "artists": artists,
                "artist": artists_str or "Desconocido",
                "genres": [],
                "disc_number": 1,
                "disc_count": 1,
                "album_name": "",
                "album_artist": artists_str or "Desconocido",
                "duration": max(1, duration),
                "year": 0,
                "date": "",
                "track_number": index + 1,
                "tracks_count": total,
                "song_id": song_id,
                "explicit": bool(track.get("explicit", False)),
                "publisher": "",
                "url": f"https://open.spotify.com/track/{song_id}" if song_id else "",
                "isrc": None,
                "cover_url": None,
                "copyright_text": None,
            }
        )

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(songs, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return len(songs)


def _sanitize_filename_part(text: str) -> str:
    """Misma limpieza que aplica spotdl a {artist} y {title}."""
    output = "".join(ch for ch in str(text or "") if ch not in "/?\\*|<>")
    output = re.sub(r"\s{2,}", " ", output)
    return output.replace('"', "'").replace(":", "-")


def _expected_mp3_path(track, output_dir) -> Path:
    """Ruta que generará spotdl para una canción con la plantilla actual."""
    artists = _split_artists(track.get("artists"))
    artist = artists[0] if artists else "Desconocido"
    title = _clean_spotify_text(track.get("title"))
    name = (
        f"{_sanitize_filename_part(artist)} - "
        f"{_sanitize_filename_part(title)}.mp3"
    )
    return Path(output_dir) / name


def _missing_embed_tracks(tracks, output_dir):
    """Canciones del embed que aún no tienen su MP3 en la carpeta."""
    missing = []
    for track in tracks or []:
        try:
            if not _expected_mp3_path(track, output_dir).exists():
                missing.append(track)
        except OSError:
            missing.append(track)
    return missing


def _reset_spotdl_client() -> None:
    """spotdl guarda un singleton y falla en la segunda descarga del proceso.

    Sin este reset, al pulsar Descargar dos veces en la misma sesión aparece
    "A spotify client has already been initialized".
    """
    try:
        from spotdl.utils.spotify import SpotifyClient

        SpotifyClient._instance = None
        SpotifyClient._use_official_api = False
    except Exception:
        pass


def _install_no_window_patch():
    """Evitar ventanas de consola de ffmpeg/deno en el .exe --windowed.

    En Windows, un proceso de consola hijo (ffmpeg) crea una ventana nueva si
    el padre no tiene consola. Se parchean subprocess.Popen y
    asyncio.create_subprocess_exec para añadir CREATE_NO_WINDOW. Devuelve una
    función para restaurar los parches.
    """
    if not IS_WINDOWS:
        return lambda: None

    import subprocess as _subprocess
    import asyncio as _asyncio

    create_no_window = getattr(_subprocess, "CREATE_NO_WINDOW", 0x08000000)
    orig_popen = _subprocess.Popen
    orig_create = _asyncio.create_subprocess_exec

    class _NoWindowPopen(orig_popen):
        def __init__(self, *args, **kwargs):
            kwargs["creationflags"] = (
                kwargs.get("creationflags", 0) | create_no_window
            )
            super().__init__(*args, **kwargs)

    async def _no_window_create(*args, **kwargs):
        kwargs["creationflags"] = (
            kwargs.get("creationflags", 0) | create_no_window
        )
        return await orig_create(*args, **kwargs)

    _subprocess.Popen = _NoWindowPopen
    _asyncio.create_subprocess_exec = _no_window_create

    def restore():
        _subprocess.Popen = orig_popen
        _asyncio.create_subprocess_exec = orig_create

    return restore


def _run_spotdl_in_process(spotdl_args, emit):
    """Ejecutar spotdl dentro de este proceso (modo frozen).

    - Redirige stdout/stderr a `emit` línea a línea (rich usa \\r).
    - Neutraliza signal.signal (spotdl lo llama y falla fuera del hilo principal).
    - Añade _internal/ al PATH para que yt-dlp encuentre ffmpeg/deno.
    - En Windows, añade CREATE_NO_WINDOW a ffmpeg/deno (sin ventanas negras).
    - Ajusta sys.argv y desactiva sys.frozen (si no, spotdl arranca su web UI).

    Devuelve el código de salida de spotdl. Las excepciones inesperadas se
    propagan al llamador.
    """
    import io
    import signal as _signal

    old_argv = sys.argv
    old_stdout = sys.stdout
    old_stderr = sys.stderr
    old_frozen = getattr(sys, "frozen", False)
    old_signal = _signal.signal
    restore_no_window = _install_no_window_patch()

    class _PipeWriter(io.TextIOBase):
        def __init__(self, emit_line):
            self._emit_line = emit_line
            self._buf = ""

        def write(self, s):
            # Rich puede escribir con \r (barras de progreso) sin \n; tratamos
            # ambos como separadores para que las líneas lleguen al log.
            self._buf += s.replace("\r", "\n")
            while "\n" in self._buf:
                line, self._buf = self._buf.split("\n", 1)
                if line.strip():
                    self._emit_line(line.strip())
            return len(s)

        def flush(self):
            pass

    _signal.signal = lambda *a, **kw: None
    # Si una pasada anterior inicializó SpotifyClient, spotdl aborta. Resetear
    # antes de cada pasada permite reintentar canciones en la misma sesión.
    _reset_spotdl_client()
    try:
        # yt-dlp busca deno/ffmpeg junto al exe (sys.executable), pero en el
        # bundle onedir están en _internal/. Añadimos _internal/ al PATH.
        exe_dir = os.path.dirname(sys.executable)
        internal = os.path.join(exe_dir, "_internal")
        if os.path.isdir(internal):
            os.environ["PATH"] = internal + os.pathsep + os.environ.get("PATH", "")

        # macOS: ffmpeg va dentro del .app (Contents/MacOS) y deno se instala
        # en ~/.deno/bin; el PATH de un .app lanzado desde Finder no los
        # incluye. Añadimos sus carpetas para que spotdl y yt-dlp los vean.
        _extra_dirs = [
            exe_dir,
            os.path.join(exe_dir, "_internal"),
            os.path.expanduser("~/.deno/bin"),
            os.path.expanduser("~/.local/bin"),
            "/opt/homebrew/bin",
            "/usr/local/bin",
        ]
        _path_parts = os.environ.get("PATH", "").split(os.pathsep)
        for _dir in _extra_dirs:
            if os.path.isdir(_dir) and _dir not in _path_parts:
                os.environ["PATH"] = _dir + os.pathsep + os.environ.get("PATH", "")
                _path_parts.insert(0, _dir)

        sys.argv = ["spotdl", "download"] + spotdl_args
        sys.frozen = False  # type: ignore[attr-defined]
        writer = _PipeWriter(emit)
        sys.stdout = writer
        # spotdl escribe avisos importantes (p. ej. rate limit) por stderr.
        sys.stderr = writer
        from spotdl.console.entry_point import entry_point as _ep
        exit_code = 0
        try:
            _ep()
        except SystemExit as exc:
            code = exc.code
            if isinstance(code, int):
                exit_code = code
            elif code is not None:
                exit_code = 1
        except Exception:
            exit_code = 1
            raise
    finally:
        _reset_spotdl_client()
        restore_no_window()
        _signal.signal = old_signal
        sys.argv = old_argv
        sys.stdout = old_stdout
        sys.stderr = old_stderr
        if old_frozen:
            sys.frozen = True  # type: ignore[attr-defined]
        else:
            try:
                del sys.frozen  # type: ignore[attr-defined]
            except AttributeError:
                pass
    return exit_code



class SpotifyDownloader(customtkinter.CTk):
    def __init__(self):
        super().__init__()

        # Ventana
        self.title(f"{APP_NAME} {APP_VERSION}")
        self.geometry("700x600")
        self.minsize(600, 500)

        # Configurar grid
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # Estado
        self.download_dir = customtkinter.StringVar(value="")
        self.is_downloading = False
        self.download_process = None
        self.download_thread = None
        self.mp3_count = 0
        self.total_tracks = 0
        self.existing_mp3s = 0
        self.failed_tracks = []
        self.last_result = None
        self.lock = threading.Lock()

        # Log a fichero (diagnóstico persistente)
        self._log_path = _app_data_dir() / "spotify-downloader.log"
        self._log_fh = None
        try:
            self._log_path.parent.mkdir(parents=True, exist_ok=True)
            self._log_fh = open(self._log_path, "a", encoding="utf-8", buffering=1)
        except Exception:
            pass

        # Frame contenedor con padding (evita padx en columnconfigure)
        self._content_frame = customtkinter.CTkFrame(self, fg_color="transparent")
        self._content_frame.grid(row=1, column=0, sticky="nsew", padx=20, pady=10)
        self._content_frame.columnconfigure(0, weight=1)
        self._content_frame.columnconfigure(1, weight=0)

        # Widgets
        self._create_header()
        self._create_body()
        self._create_footer()

        if self._log_fh:
            self._log(f"📝 Registro: {self._log_path}")

        # Verificar dependencias al inicio
        self.after(100, lambda: self._check_deps())

    def _create_header(self):
        """Cabecera con título."""
        header_frame = customtkinter.CTkFrame(self._content_frame, fg_color="transparent")
        header_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(20, 10))

        title_label = customtkinter.CTkLabel(
            header_frame,
            text="🎵 Spotify Playlist Downloader",
            font=customtkinter.CTkFont(size=24, weight="bold"),
            text_color="#1DB954"  # Verde Spotify
        )
        title_label.pack()

        subtitle = customtkinter.CTkLabel(
            header_frame,
            text="Descarga canciones de Spotify como MP3 desde YouTube Music",
            font=customtkinter.CTkFont(size=12),
            text_color="#888"
        )
        subtitle.pack(pady=(4, 0))

    def _create_body(self):
        """Cuerpo principal de la app."""
        body_frame = customtkinter.CTkFrame(self._content_frame)
        body_frame.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=10)
        body_frame.columnconfigure(0, weight=1)
        body_frame.rowconfigure(0, weight=0)
        body_frame.rowconfigure(1, weight=0)
        body_frame.rowconfigure(2, weight=0)
        body_frame.rowconfigure(3, weight=1)

        # 1. URL del playlist
        url_frame = customtkinter.CTkFrame(body_frame, fg_color="transparent")
        url_frame.grid(row=0, column=0, sticky="ew", pady=(10, 5))

        url_label = customtkinter.CTkLabel(
            url_frame,
            text="URL de la playlist de Spotify:",
            font=customtkinter.CTkFont(size=13, weight="bold"),
            text_color="#ccc"
        )
        url_label.pack(anchor="w")

        self.url_entry = customtkinter.CTkEntry(
            url_frame,
            height=40,
            font=customtkinter.CTkFont(size=13),
            placeholder_text="https://open.spotify.com/playlist/..."
        )
        self.url_entry.pack(fill="x", pady=(4, 0))

        # 2. Directorio de descarga
        dir_frame = customtkinter.CTkFrame(body_frame, fg_color="transparent")
        dir_frame.grid(row=1, column=0, sticky="ew", pady=(15, 5))

        dir_label = customtkinter.CTkLabel(
            dir_frame,
            text="Carpeta de descarga:",
            font=customtkinter.CTkFont(size=13, weight="bold"),
            text_color="#ccc"
        )
        dir_label.pack(anchor="w")

        dir_input_frame = customtkinter.CTkFrame(dir_frame)
        dir_input_frame.pack(fill="x", pady=(4, 0))
        dir_input_frame.columnconfigure(0, weight=1)

        self.dir_entry = customtkinter.CTkEntry(
            dir_input_frame,
            height=40,
            font=customtkinter.CTkFont(size=13),
            textvariable=self.download_dir,
            placeholder_text="Elige una carpeta..."
        )
        self.dir_entry.grid(row=0, column=0, sticky="ew", padx=(0, 5))

        self.browse_btn = customtkinter.CTkButton(
            dir_input_frame,
            text="📁 Elegir carpeta",
            height=40,
            font=customtkinter.CTkFont(size=13),
            fg_color="#2D2D2D",
            hover_color="#3D3D3D",
            text_color="#fff",
            command=self._browse_directory
        )
        self.browse_btn.grid(row=0, column=1)

        # 3. Botón de descarga
        self.download_btn = customtkinter.CTkButton(
            body_frame,
            text="⬇️ Descargar Playlist",
            height=50,
            font=customtkinter.CTkFont(size=16, weight="bold"),
            fg_color="#1DB954",
            hover_color="#158A3E",
            corner_radius=10,
            command=self._start_download
        )
        self.download_btn.grid(row=2, column=0, pady=(15, 10), sticky="ew")

        # 4. Log / progreso
        log_frame = customtkinter.CTkFrame(body_frame)
        log_frame.grid(row=3, column=0, sticky="nsew", pady=(5, 10))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        log_label = customtkinter.CTkLabel(
            log_frame,
            text="Progreso:",
            font=customtkinter.CTkFont(size=13, weight="bold"),
            text_color="#ccc"
        )
        log_label.grid(row=0, column=0, sticky="w", padx=10, pady=(8, 0))

        # Barra de progreso
        self.progress_bar = customtkinter.CTkProgressBar(
            log_frame,
            height=8,
            corner_radius=4,
            fg_color="#2D2D2D",
            progress_color="#1DB954"
        )
        self.progress_bar.grid(row=1, column=0, sticky="ew", padx=10, pady=(5, 0))
        self.progress_bar.set(0)

        # Info de progreso
        self.progress_label = customtkinter.CTkLabel(
            log_frame,
            text="Listo para descargar",
            font=customtkinter.CTkFont(size=12),
            text_color="#888"
        )
        self.progress_label.grid(row=2, column=0, sticky="w", padx=10, pady=(5, 0))

        # Área de log
        self.log_text = customtkinter.CTkTextbox(
            log_frame,
            font=customtkinter.CTkFont(size=11, family="monospace"),
            corner_radius=6,
            fg_color="#1A1A1A",
            text_color="#0f0",
            activate_scrollbars=True
        )
        self.log_text.grid(row=3, column=0, sticky="nsew", padx=10, pady=(5, 10))
        self.log_text.configure(state="disabled")

    def _create_footer(self):
        """Pie de la app."""
        footer_frame = customtkinter.CTkFrame(self._content_frame, fg_color="transparent")
        footer_frame.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(5, 15))

        status_icon = customtkinter.CTkLabel(
            footer_frame,
            text="🟢",
            text_color="#1DB954",
            font=customtkinter.CTkFont(size=14)
        )
        status_icon.pack(side="left")

        deps_label = customtkinter.CTkLabel(
            footer_frame,
            text="Dependencias: verificando...",
            font=customtkinter.CTkFont(size=11),
            text_color="#888"
        )
        deps_label.pack(side="left", padx=(8, 0))
        self.deps_label = deps_label

        # Configuración de credenciales propias (opcional)
        settings_btn = customtkinter.CTkButton(
            footer_frame,
            text="⚙️",
            width=34,
            height=26,
            font=customtkinter.CTkFont(size=13),
            fg_color="#2D2D2D",
            hover_color="#3D3D3D",
            command=self._open_settings
        )
        settings_btn.pack(side="right")

        self.creds_label = customtkinter.CTkLabel(
            footer_frame,
            text="",
            font=customtkinter.CTkFont(size=11),
            text_color="#888"
        )
        self.creds_label.pack(side="right", padx=(8, 0))
        self._update_creds_label()

    def _update_creds_label(self):
        """Actualizar el indicador de credenciales propias."""
        cfg = _load_config()
        if cfg.get("client_id") and cfg.get("client_secret"):
            self.creds_label.configure(
                text="🔑 Credenciales propias configuradas", text_color="#1DB954"
            )
        else:
            self.creds_label.configure(
                text="🔑 Modo público (sin credenciales)", text_color="#888"
            )

    def _open_settings(self):
        """Ventana de configuración de credenciales propias (opcional)."""
        win = customtkinter.CTkToplevel(self)
        win.title("Configuración de Spotify")
        win.geometry("600x540")
        win.minsize(520, 480)
        win.transient(self)
        win.grab_set()
        win.after(100, win.lift)

        cfg = _load_config()

        title = customtkinter.CTkLabel(
            win,
            text="Credenciales propias de Spotify (opcional)",
            font=customtkinter.CTkFont(size=17, weight="bold"),
            text_color="#1DB954"
        )
        title.pack(padx=20, pady=(18, 8), anchor="w")

        help_text = (
            "Por defecto la app lee la lista de canciones de la página pública "
            "de Spotify, sin credenciales.\n\n"
            "Configura credenciales propias si la playlist tiene más de 100 "
            "canciones o si el modo público falla. También sirven para evitar "
            "los límites de la app compartida.\n\n"
            "Las playlists privadas requerirían iniciar sesión con tu cuenta "
            "(no soportado todavía).\n\n"
            "1. Entra en developer.spotify.com/dashboard y crea una app (gratis).\n"
            "2. Copia el Client ID y el Client Secret.\n"
            "3. Pégalos aquí y pulsa Guardar."
        )
        help_label = customtkinter.CTkLabel(
            win,
            text=help_text,
            font=customtkinter.CTkFont(size=12),
            justify="left",
            wraplength=545,
            text_color="#ccc"
        )
        help_label.pack(padx=20, pady=(0, 10), anchor="w")

        link_btn = customtkinter.CTkButton(
            win,
            text="🌐 Abrir Spotify for Developers",
            height=32,
            font=customtkinter.CTkFont(size=12),
            fg_color="#2D2D2D",
            hover_color="#3D3D3D",
            command=lambda: webbrowser.open("https://developer.spotify.com/dashboard")
        )
        link_btn.pack(padx=20, pady=(0, 14), anchor="w")

        id_label = customtkinter.CTkLabel(
            win, text="Client ID:", font=customtkinter.CTkFont(size=12, weight="bold"),
            text_color="#ccc"
        )
        id_label.pack(padx=20, anchor="w")
        id_entry = customtkinter.CTkEntry(win, height=36, font=customtkinter.CTkFont(size=12))
        id_entry.pack(padx=20, pady=(4, 10), fill="x")
        id_entry.insert(0, cfg.get("client_id", ""))

        secret_label = customtkinter.CTkLabel(
            win, text="Client Secret:", font=customtkinter.CTkFont(size=12, weight="bold"),
            text_color="#ccc"
        )
        secret_label.pack(padx=20, anchor="w")
        secret_entry = customtkinter.CTkEntry(
            win, height=36, font=customtkinter.CTkFont(size=12), show="*"
        )
        secret_entry.pack(padx=20, pady=(4, 10), fill="x")
        secret_entry.insert(0, cfg.get("client_secret", ""))

        note = customtkinter.CTkLabel(
            win,
            text=f"Se guardan solo en este ordenador: {_app_data_dir() / 'config.json'}",
            font=customtkinter.CTkFont(size=10),
            text_color="#777",
            wraplength=545,
            justify="left"
        )
        note.pack(padx=20, pady=(0, 12), anchor="w")

        buttons = customtkinter.CTkFrame(win, fg_color="transparent")
        buttons.pack(padx=20, pady=(0, 18), fill="x")

        def save_creds():
            cid = id_entry.get().strip()
            csec = secret_entry.get().strip()
            if not cid or not csec:
                messagebox.showwarning(
                    "Configuración",
                    "Rellena el Client ID y el Client Secret, o pulsa Borrar.",
                    parent=win
                )
                return
            _save_config({"client_id": cid, "client_secret": csec})
            self._update_creds_label()
            self._log("🔑 Credenciales propias guardadas")
            messagebox.showinfo(
                "Configuración",
                "Credenciales guardadas. Se usarán en la próxima descarga.",
                parent=win
            )
            win.destroy()

        def clear_creds():
            if not messagebox.askyesno(
                "Configuración", "¿Borrar las credenciales guardadas?", parent=win
            ):
                return
            try:
                (_app_data_dir() / "config.json").unlink()
            except FileNotFoundError:
                pass
            except Exception as e:
                messagebox.showerror("Configuración", f"No se pudo borrar: {e}", parent=win)
                return
            self._update_creds_label()
            self._log("🔑 Credenciales propias borradas")
            id_entry.delete(0, "end")
            secret_entry.delete(0, "end")

        test_btn = customtkinter.CTkButton(
            buttons,
            text="Probar",
            width=90,
            height=34,
            font=customtkinter.CTkFont(size=12),
            fg_color="#2D2D2D",
            hover_color="#3D3D3D"
        )
        test_btn.pack(side="left")

        def test_creds():
            cid = id_entry.get().strip()
            csec = secret_entry.get().strip()
            if not cid or not csec:
                messagebox.showwarning(
                    "Configuración", "Rellena el Client ID y el Client Secret.", parent=win
                )
                return
            test_btn.configure(state="disabled", text="⏳ Probando...")

            def worker():
                ok = False
                msg = ""
                try:
                    auth = base64.b64encode(f"{cid}:{csec}".encode()).decode()
                    req = urllib.request.Request(
                        "https://accounts.spotify.com/api/token",
                        data=b"grant_type=client_credentials",
                        headers={"Authorization": f"Basic {auth}"},
                        method="POST",
                    )
                    ctx = ssl.create_default_context()
                    try:
                        import certifi
                        ctx = ssl.create_default_context(cafile=certifi.where())
                    except ImportError:
                        pass
                    with urllib.request.urlopen(req, timeout=15, context=ctx) as r:
                        ok = r.status == 200
                        msg = "Credenciales válidas ✅" if ok else f"HTTP {r.status}"
                except urllib.error.HTTPError as e:
                    msg = (
                        f"Error HTTP {e.code}. Revisa el Client ID/Secret "
                        "o el estado de la app en el dashboard."
                    )
                except Exception as e:
                    msg = f"Error de conexión: {e}"

                def done():
                    test_btn.configure(state="normal", text="Probar")
                    if ok:
                        messagebox.showinfo("Prueba de credenciales", msg, parent=win)
                    else:
                        messagebox.showerror("Prueba de credenciales", msg, parent=win)

                self.after(0, done)

            threading.Thread(target=worker, daemon=True).start()

        test_btn.configure(command=test_creds)

        save_btn = customtkinter.CTkButton(
            buttons,
            text="Guardar",
            width=100,
            height=34,
            font=customtkinter.CTkFont(size=12, weight="bold"),
            fg_color="#1DB954",
            hover_color="#158A3E",
            command=save_creds
        )
        save_btn.pack(side="right")

        clear_btn = customtkinter.CTkButton(
            buttons,
            text="Borrar",
            width=90,
            height=34,
            font=customtkinter.CTkFont(size=12),
            fg_color="#2D2D2D",
            hover_color="#3D3D3D",
            command=clear_creds
        )
        clear_btn.pack(side="right", padx=(0, 8))

        close_btn = customtkinter.CTkButton(
            buttons,
            text="Cerrar",
            width=90,
            height=34,
            font=customtkinter.CTkFont(size=12),
            fg_color="#2D2D2D",
            hover_color="#3D3D3D",
            command=win.destroy
        )
        close_btn.pack(side="right", padx=(0, 8))


    # ── Directorio ──
    def _browse_directory(self):
        """Abrir selector de directorio."""
        from tkinter import filedialog
        dir_path = filedialog.askdirectory(title="Seleccionar carpeta de descarga")

        if dir_path:
            self.download_dir.set(dir_path)
            self._log(f"📁 Carpeta seleccionada: {dir_path}")
            # Escanear MP3s ya existentes para modo reanudación
            existing = len(list(Path(dir_path).glob("*.mp3")))
            if existing > 0:
                self.existing_mp3s = existing
                self._log(f"   ♻️ Detectados {existing} MP3s existentes — "
                          f"se descargarán solo las canciones que faltan")
            else:
                self.existing_mp3s = 0

    def _count_existing_mp3s(self, output_dir):
        """Contar MP3s ya presentes en la carpeta (para reanudación)."""
        try:
            return len(list(Path(output_dir).glob("*.mp3")))
        except Exception:
            return 0

    # ── Dependencias ──
    def _check_deps(self):
        """Verificar dependencias al inicio."""
        deps = self._get_deps_status()
        missing = [d for d, info in deps.items() if not info["installed"]]

        if missing:
            self._log(f"⚠️ Faltan dependencias: {', '.join(missing)}")
            self._log("Se instalarán automáticamente al comenzar la descarga.")
            self.deps_label.configure(text=f"🟡 Faltan: {', '.join(missing)}")
            # Mostrar botón de instalación manual
            if not hasattr(self, "install_deps_btn"):
                self.install_deps_btn = customtkinter.CTkButton(
                    self._content_frame,
                    text="📦 Instalar dependencias ahora",
                    height=32,
                    font=customtkinter.CTkFont(size=12),
                    fg_color="#2D2D2D",
                    hover_color="#3D3D3D",
                    command=self._install_deps_clicked
                )
                self.install_deps_btn.grid(row=3, column=0, pady=(5, 5))
        else:
            self.deps_label.configure(text="🟢 Todas las dependencias listas")

    def _install_deps_clicked(self):
        """Instalar dependencias al pulsar el botón."""
        self.install_deps_btn.configure(state="disabled", text="⏳ Instalando...")
        threading.Thread(target=self._install_deps_thread, daemon=True).start()

    def _install_deps_thread(self):
        """Worker de instalación en hilo secundario."""
        self._install_deps()
        # Re-verificar y actualizar UI
        deps = self._get_deps_status()
        missing = [d for d, info in deps.items() if not info["installed"]]
        if missing:
            self.deps_label.configure(text=f"🟡 Faltan: {', '.join(missing)}")
            self.install_deps_btn.configure(state="normal", text="📦 Reintentar instalación")
        else:
            self.deps_label.configure(text="🟢 Todas las dependencias listas")
            self.install_deps_btn.grid_remove()

    def _find_binary(self, name):
        """Buscar un binario en PATH y rutas conocidas del sistema.

        En modo frozen (PyInstaller), los binarios adjuntos se buscan junto
        al ejecutable (sys._MEIPASS para onefile, directorio del exe para
        onedir).
        """
        # Primero intentar con shutil.which (PATH estándar)
        result = shutil.which(name)
        if result:
            return result

        # En modo script, _install_deps deja ffmpeg/deno junto a main.py
        if not getattr(sys, "frozen", False) and "__file__" in globals():
            script_dir = os.path.dirname(os.path.abspath(__file__))
            candidate = os.path.join(
                script_dir, name + ".exe" if IS_WINDOWS else name
            )
            if os.path.isfile(candidate):
                return candidate

        # En modo frozen: buscar los binarios adjuntos junto al ejecutable
        if getattr(sys, "frozen", False):
            exe_dir = os.path.dirname(sys.executable)
            for base in [exe_dir, getattr(sys, "_MEIPASS", None),
                         os.path.join(exe_dir, "_internal")]:
                if not base:
                    continue
                candidate = os.path.join(base, name + ".exe" if IS_WINDOWS else name)
                if os.path.isfile(candidate):
                    return candidate

        # Rutas comunes donde pueden estar los binarios
        search_paths = [
            "/usr/local/bin",
            "/opt/homebrew/bin",
            "/usr/bin",
            "/bin",
            "/sbin",
            os.path.expanduser("~/bin"),
            os.path.expanduser("~/.local/bin"),
            os.path.expanduser("~/.deno/bin"),
            "/opt/homebrew/sbin",
        ]

        # Agregar el bin/ del Python framework (donde pip instala scripts)
        python_bin = os.path.join(
            sys.prefix, "bin"
        )
        if os.path.isdir(python_bin):
            search_paths.append(python_bin)

        # También buscar en site-packages/bin por si acaso
        for py_ver in ["3.11", "3.12", "3.10", "3.9"]:
            candidate = f"/Library/Frameworks/Python.framework/Versions/{py_ver}/bin"
            if os.path.isdir(candidate):
                search_paths.append(candidate)

        # En Windows, agregar rutas típicas (incluyendo Scripts del Python del sistema)
        if IS_WINDOWS:
            search_paths.extend([
                os.path.expandvars(r"%ProgramFiles%\ffmpeg\bin"),
                os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WindowsApps"),
                # Scripts de pip en el Python del sistema (donde se instala spotdl)
                os.path.expandvars(r"%APPDATA%\Python\Python314\Scripts"),
                os.path.expandvars(r"%APPDATA%\Python\Python313\Scripts"),
                os.path.expandvars(r"%APPDATA%\Python\Python312\Scripts"),
                os.path.expandvars(r"%APPDATA%\Python\Python311\Scripts"),
                os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python314\Scripts"),
                os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python313\Scripts"),
                os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python312\Scripts"),
                os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python311\Scripts"),
            ])

        for search_dir in search_paths:
            candidate = os.path.join(search_dir, name)
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
            # En Windows el binario puede tener .exe
            if IS_WINDOWS:
                candidate_exe = os.path.join(search_dir, name + ".exe")
                if os.path.isfile(candidate_exe):
                    return candidate_exe

        return None

    def _get_deps_status(self):
        """Verificar si cada dependencia está instalada."""
        deps = {
            "spotdl": "spotdl",
            "ffmpeg": "ffmpeg",
            "yt-dlp": "yt-dlp",
            "deno": "deno",
        }
        status = {}
        for name, cmd in deps.items():
            found_path = self._find_binary(cmd)
            # En modo frozen, yt-dlp y spotdl van como módulos Python embebidos
            # (no como binarios), así que se verifican con importlib.
            if not found_path and getattr(sys, "frozen", False):
                module_name = name.replace("-", "_")
                try:
                    import importlib.util
                    spec = importlib.util.find_spec(module_name)
                    if spec is not None:
                        found_path = f"(módulo embebido: {module_name})"
                except Exception:
                    pass
            status[name] = {
                "installed": found_path is not None,
                "path": found_path
            }
        return status

    def _install_deps(self):
        """Instalar dependencias faltantes."""
        deps_status = self._get_deps_status()
        installed_any = False
        frozen = getattr(sys, "frozen", False)

        for name, info in deps_status.items():
            if not info["installed"]:
                self._log(f"📦 Instalando {name}...")
                if frozen and name in ("spotdl", "yt-dlp"):
                    # En modo frozen los módulos van empaquetados; pip no
                    # existe, así que solo se avisa.
                    self._log(f"   ⚠️ {name} no encontrado en el bundle")
                elif name == "spotdl":
                    self._log("   (esto puede tardar unos minutos)")
                    result = subprocess.run(
                        [sys.executable, "-m", "pip", "install", "--quiet", "spotdl"],
                        capture_output=True, text=True,
                        creationflags=_NO_WINDOW
                    )
                    if result.returncode == 0:
                        self._log(f"   ✅ {name} instalado")
                        installed_any = True
                    else:
                        self._log(f"   ❌ Error instalando {name}")
                elif name == "yt-dlp":
                    result = subprocess.run(
                        [sys.executable, "-m", "pip", "install", "--quiet", "yt-dlp"],
                        capture_output=True, text=True,
                        creationflags=_NO_WINDOW
                    )
                    if result.returncode == 0:
                        self._log(f"   ✅ {name} instalado")
                        installed_any = True
                    else:
                        self._log(f"   ❌ Error instalando {name}")
                elif name == "ffmpeg":
                    self._log(f"   Instalando {name}...")
                    if IS_WINDOWS:
                        self._install_ffmpeg_windows()
                    elif IS_MAC:
                        self._install_ffmpeg_mac()
                    else:
                        self._log("   (ffmpeg requerido pero no se pudo detectar el sistema)")
                        installed_any = True  # asumimos que el usuario lo tiene
                elif name == "deno":
                    self._install_deno()

        if installed_any:
            self._log("✅ Dependencias instaladas correctamente")
        else:
            self._log("ℹ️ Todas las dependencias ya estaban instaladas")

    def _install_ffmpeg_windows(self):
        """Instalar ffmpeg en Windows descargando un binario."""
        self._log("   Descargando ffmpeg para Windows...")
        try:
            # BtbN/FFmpeg-Builds es el mirror más confiable
            url = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"

            with tempfile.TemporaryDirectory() as tmpdir:
                zip_path = os.path.join(tmpdir, "ffmpeg.zip")
                urllib.request.urlretrieve(url, zip_path)

                import zipfile
                with zipfile.ZipFile(zip_path, 'r') as z:
                    z.extractall(tmpdir)

                # Buscar el binario ffmpeg.exe
                for root, dirs, files in os.walk(tmpdir):
                    if "ffmpeg.exe" in files:
                        ffmpeg_exe = os.path.join(root, "ffmpeg.exe")
                        # Copiar al directorio del script
                        script_dir = Path(__file__).parent
                        dest = os.path.join(script_dir, "ffmpeg.exe")
                        shutil.copy2(ffmpeg_exe, dest)
                        self._log(f"   ✅ ffmpeg.exe copiado")
                        return
                self._log("   ⚠️ ffmpeg no encontrado en el zip")
        except Exception as e:
            self._log(f"   ⚠️ No se pudo instalar ffmpeg automáticamente: {e}")
            self._log("   Intenta instalarlo manualmente: https://ffmpeg.org/download.html")

    def _install_ffmpeg_mac(self):
        """Instalar ffmpeg en Mac."""
        self._log("   Intentando instalar ffmpeg con Homebrew...")
        brew_path = self._find_binary("brew")
        if not brew_path:
            # Rutas comunes de Homebrew
            for candidate in ["/opt/homebrew/bin/brew", "/usr/local/bin/brew"]:
                if os.path.isfile(candidate):
                    brew_path = candidate
                    break
        if not brew_path:
            self._log("   ⚠️ Homebrew no encontrado. Instala ffmpeg manualmente:")
            self._log("      https://ffmpeg.org/download.html")
            return
        result = subprocess.run(
            [brew_path, "install", "ffmpeg"],
            capture_output=True, text=True,
            creationflags=_NO_WINDOW
        )
        if result.returncode == 0:
            self._log("   ✅ ffmpeg instalado con Homebrew")
        else:
            self._log("   ⚠️ No se pudo instalar con Homebrew")

    def _install_deno(self):
        """Instalar deno."""
        self._log("   Intentando instalar deno...")
        if IS_WINDOWS:
            # En Windows descargar el zip de deno desde GitHub releases
            try:
                url = "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip"
                with tempfile.TemporaryDirectory() as tmpdir:
                    zip_path = os.path.join(tmpdir, "deno.zip")
                    urllib.request.urlretrieve(url, zip_path)
                    import zipfile
                    with zipfile.ZipFile(zip_path, 'r') as z:
                        z.extractall(tmpdir)
                    # Buscar deno.exe
                    for root, dirs, files in os.walk(tmpdir):
                        if "deno.exe" in files:
                            deno_exe = os.path.join(root, "deno.exe")
                            script_dir = Path(__file__).parent
                            dest = os.path.join(script_dir, "deno.exe")
                            shutil.copy2(deno_exe, dest)
                            self._log("   ✅ deno.exe copiado")
                            return
                self._log("   ⚠️ deno no encontrado en el zip")
            except Exception as e:
                self._log(f"   ⚠️ No se pudo instalar deno: {e}")
        else:
            curl_path = self._find_binary("curl") or "/usr/bin/curl"
            sh_path = self._find_binary("sh") or "/bin/sh"
            # deno.land/install.sh se ejecuta con sh -c "curl ... | sh"
            result = subprocess.run(
                [sh_path, "-c", f"{curl_path} -fsSL https://deno.land/install.sh | sh"],
                capture_output=True, text=True,
                creationflags=_NO_WINDOW
            )
            if result.returncode == 0:
                self._log("   ✅ deno instalado")
            else:
                self._log("   ⚠️ No se pudo instalar deno automáticamente")

    # ── Descargar playlist ──
    def _get_spotify_track_count(self, url):
        """Estimar el número de tracks en la playlist."""
        try:
            # Intentar extraer del HTML de Spotify
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            # En Windows el bundle de certs puede faltar; usar certifi si existe
            ctx = ssl.create_default_context()
            try:
                import certifi
                ctx = ssl.create_default_context(cafile=certifi.where())
            except ImportError:
                pass
            html = urllib.request.urlopen(req, timeout=10, context=ctx).read().decode('utf-8', errors='ignore')

            # Buscar número de tracks en el HTML
            count_match = re.search(r'"total":(\d+)', html)
            if count_match:
                return int(count_match.group(1))

            # Contar tracks por URI
            tracks = re.findall(r'spotify:track:[a-zA-Z0-9]+', html)
            if tracks:
                return len(tracks)

            return None
        except Exception as e:
            self._log(f"   ⚠️ No se pudo contar tracks: {e}")
            return None

    def _download_worker(self, url, output_dir):
        """Worker en hilo secundario que ejecuta spotdl."""
        # Contar MP3s existentes ANTES de empezar (para el resumen final)
        existing_at_start = self._count_existing_mp3s(output_dir)
        spotdl_file_path = None
        retry_file_path = None
        try:
            cfg = _load_config()
            client_id = (cfg.get("client_id") or "").strip()
            client_secret = (cfg.get("client_secret") or "").strip()
            use_own_creds = bool(client_id and client_secret)

            # Obtener la lista de canciones. Preferimos el embed público (sin
            # credenciales) porque la app compartida de spotdl sufre rate limit
            # 429 QUOTA_EXCEEDED con Retry-After de 24 h en --use-official-api.
            self._log("🔍 Obteniendo información de la playlist...")
            embed_tracks = None
            try:
                self._log("   Leyendo la lista pública de Spotify...")
                embed_tracks = _get_embed_tracks(url)
            except Exception as e:
                self._log(f"   ⚠️ No se pudo leer la lista pública: {e}")

            if not use_own_creds:
                if embed_tracks:
                    self.total_tracks = len(embed_tracks)
                    self._log(f"   Canciones detectadas: {self.total_tracks}")
                    if len(embed_tracks) >= 100:
                        self._log("   ⚠️ El modo público muestra como máximo 100 canciones.")
                        self._log("      Para playlists más grandes, configura credenciales propias (⚙️).")
                else:
                    # Sin credenciales NO caemos en --use-official-api: la app
                    # compartida de spotdl puede tardar 24 h en reintentar.
                    self._log("   ❌ No se pudo leer la lista pública de esta URL.")
                    self._log("      Si tiene más de 100 canciones o el modo público falla,")
                    self._log("      configura credenciales propias con el botón ⚙️.")
                    self._download_finished(False, "No se pudo leer la playlist")
                    return
            else:
                self._log("   🔑 Credenciales propias disponibles")
                # Con credenciales, si el embed toca el límite de 100 usamos la
                # API oficial para no dejar canciones fuera.
                if embed_tracks and len(embed_tracks) < 100:
                    self.total_tracks = len(embed_tracks)
                    self._log(f"   Canciones detectadas: {self.total_tracks}")
                else:
                    embed_tracks = None
                    self._log("   Consultando la API oficial de Spotify...")
                    self.total_tracks = self._get_spotify_track_count(url)

            if self.total_tracks:
                self._log(f"   Canciones a procesar: {self.total_tracks}")

            # Instalar dependencias si faltan
            deps_status = self._get_deps_status()
            missing = [name for name, info in deps_status.items() if not info["installed"]]
            if missing:
                self._log(f"\n📦 Instalando dependencias faltantes...")
                self._install_deps()

            # Verificar que spotdl esté disponible.
            # En modo frozen (PyInstaller), spotdl va empaquetado como módulo
            # Python y se ejecuta EN PROCESO (el launcher spotdl.exe del runner
            # lleva una ruta embebida a su Python que no existe en otros PCs).
            use_module = getattr(sys, "frozen", False)
            spotdl_path = None if use_module else self._find_binary("spotdl")

            if not spotdl_path and not use_module:
                # Intentar instalar de nuevo
                self._log("   Instalando spotdl...")
                subprocess.run(
                    [sys.executable, "-m", "pip", "install", "spotdl"],
                    capture_output=True, text=True,
                    creationflags=_NO_WINDOW
                )
                spotdl_path = self._find_binary("spotdl")
                if not spotdl_path:
                    self._log("   ❌ spotdl no disponible tras instalación")
                    if IS_WINDOWS:
                        self._log("   Asegúrate de tener Python 3.8+ instalado:")
                    else:
                        self._log("   Asegúrate de tener Python 3.8+ instalado en tu Mac:")
                    self._log("      https://www.python.org/downloads/")
                    self._download_finished(False, "spotdl no disponible — ¿tienes Python?")
                    return

            self._log(f"\n🎵 Iniciando descarga desde YouTube Music...")
            self._log(f"   URL: {url}")
            self._log(f"   Destino: {output_dir}")
            self._log(f"   (esto puede tardar varios minutos)")

            # Crear directorio si no existe
            os.makedirs(output_dir, exist_ok=True)

            # Limpiar la URL de parámetros de tracking (?si=...&utm_source=...)
            clean_url = url.split("?")[0]

            # ffmpeg: spotdl lo busca en PATH, pero el .app empaquetado no lo tiene.
            # Se le pasa la ruta explícita con --ffmpeg si se localiza.
            extra_args = []
            ffmpeg_path = self._find_binary("ffmpeg")
            if ffmpeg_path:
                extra_args += ["--ffmpeg", ffmpeg_path]

            # Si tenemos la lista del embed público, generamos un fichero
            # .spotdl con las canciones ya resueltas. spotdl lo carga sin
            # consultar Spotify: busca cada una directamente en YouTube Music.
            # (Las búsquedas de texto harían que spotdl llamara a spotapi y se
            # colgara con curl_cffi, o diera 429 con la app compartida.)
            if embed_tracks:
                spotdl_file_path = (
                    Path(tempfile.gettempdir()) / "spotify-downloader-tracks.spotdl"
                )
                written = _write_spotdl_file(embed_tracks, spotdl_file_path)
                base_args = [str(spotdl_file_path)]
                self._log(
                    f"   🔎 {written} canciones preparadas para YouTube Music"
                )
            else:
                base_args = [clean_url]

            spotdl_args = base_args + [
                "--audio", "youtube-music",
                "--format", "mp3",
                "--headless",
                "--simple-tui",
                "--respect-skip-file",
                "--output", os.path.join(output_dir, "{artist} - {title}"),
            ] + extra_args

            # La API oficial solo se usa si no hay lista del embed (más de 100
            # canciones o fallo del modo público).
            if not embed_tracks:
                spotdl_args += ["--use-official-api"]
                if use_own_creds:
                    spotdl_args += [
                        "--client-id", client_id,
                        "--client-secret", client_secret,
                    ]

            # Guardar todas las líneas de spotdl para el resumen final
            self._spotdl_lines = []

            def _run_spotdl_pass(args_to_run):
                """Ejecutar una pasada de spotdl (frozen en proceso o subprocess)."""
                if use_module:
                    # ── Modo frozen: ejecutar spotdl en proceso ──
                    import queue as _queue

                    self._log("=" * 60)
                    out_queue: "_queue.Queue" = _queue.Queue()
                    pass_exit_code = 1

                    def _run_spotdl():
                        """Ejecuta spotdl en proceso capturando su salida."""
                        nonlocal pass_exit_code
                        try:
                            self._log(
                                f"   ▶ Ejecutando spotdl en proceso con args: {args_to_run}"
                            )
                            pass_exit_code = _run_spotdl_in_process(
                                args_to_run, out_queue.put
                            )
                        except Exception as exc:
                            # Capturar cualquier excepción y mostrarla en el log,
                            # si no se pierde en silencio.
                            import traceback
                            detail = str(exc)
                            if hasattr(exc, "error") and exc.error:
                                detail += f" | Detalle: {exc.error}"
                            self._log(f"   ❌ Error en spotdl: {detail}")
                            self._log(traceback.format_exc())
                        finally:
                            out_queue.put(None)  # señal de fin

                    # NO daemon=True: el hilo debe vivir hasta que spotdl termine,
                    # si no el ThreadPoolExecutor interno de spotdl se cierra antes
                    # y da "cannot schedule new futures after shutdown".
                    threading.Thread(target=_run_spotdl).start()
                    self._log("   ⏳ Esperando líneas de spotdl...")

                    import time as _time
                    _last_line_time = _time.time()
                    _last_mp3_count = -1
                    while True:
                        try:
                            line = out_queue.get(timeout=0.5)
                        except _queue.Empty:
                            # Monitoreo de MP3s en disco: muestra progreso real
                            # aunque rich no emita líneas (barras con \r).
                            try:
                                current_mp3s = len(list(Path(output_dir).glob("*.mp3")))
                                if current_mp3s != _last_mp3_count:
                                    self._log(f"   🎵 {current_mp3s} MP3 en la carpeta...")
                                    _last_mp3_count = current_mp3s
                            except Exception:
                                pass
                            # Heartbeat: si pasan 20s sin líneas ni cambios, avisar
                            if _time.time() - _last_line_time > 20:
                                self._log("   ⏳ Siguiendo descargando... (puede tardar varios minutos)")
                                _last_line_time = _time.time()
                            continue
                        if line is None:
                            break
                        _last_line_time = _time.time()
                        self._process_spotdl_line(line, output_dir)

                    return pass_exit_code

                # ── Modo script: ejecutar spotdl como subprocess ──
                cmd = [spotdl_path] + args_to_run
                self._log(f"\n▶ Ejecutando: {' '.join(cmd)}")
                self._log("=" * 60)

                process = subprocess.Popen(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    encoding='utf-8',
                    errors='replace',
                    creationflags=_NO_WINDOW
                )

                self.download_process = process
                self.mp3_count = 0

                while True:
                    line = process.stdout.readline()
                    if not line and process.poll() is not None:
                        break
                    if line:
                        self._process_spotdl_line(line.rstrip('\n').strip(), output_dir)

                return process.wait()

            returncode = _run_spotdl_pass(spotdl_args)

            # ── Reintento de las que hayan fallado ──
            # YouTube Music a veces devuelve vídeos con restricción de edad o
            # que yt-dlp no puede bajar. En la segunda pasada usamos YouTube
            # normal, que suele tener otra copia disponible.
            missing_tracks = (
                _missing_embed_tracks(embed_tracks, output_dir)
                if embed_tracks else []
            )
            if missing_tracks:
                self._log(
                    f"\n♻️ Quedan {len(missing_tracks)} canciones. "
                    "Reintentando con YouTube..."
                )
                for track in missing_tracks[:10]:
                    self._log(
                        f"      - {track.get('artists', '')} - "
                        f"{track.get('title', '')}"
                    )
                if len(missing_tracks) > 10:
                    self._log(f"      ... y {len(missing_tracks) - 10} más")

                retry_file_path = (
                    Path(tempfile.gettempdir()) / "spotify-downloader-retry.spotdl"
                )
                _write_spotdl_file(missing_tracks, retry_file_path)
                retry_args = [str(retry_file_path)] + spotdl_args[1:]
                try:
                    retry_args[retry_args.index("youtube-music")] = "youtube"
                except ValueError:
                    pass
                retry_code = _run_spotdl_pass(retry_args)
                if retry_code == 0:
                    returncode = 0
                missing_tracks = _missing_embed_tracks(embed_tracks, output_dir)

            # ── Resumen final (común a ambos modos) ──
            final_count = len(list(Path(output_dir).glob("*.mp3")))

            # Canciones nuevas = totales menos las que ya había al empezar
            new_downloaded = max(0, final_count - existing_at_start)

            self._log("=" * 60)
            all_present = bool(embed_tracks) and not missing_tracks
            if returncode == 0 or returncode is None or all_present:
                self._log(f"\n✅ ¡Descarga completada!")
                self._log(f"   Canciones nuevas descargadas: {new_downloaded}")
                if existing_at_start > 0:
                    self._log(f"   Ya existían de antes: {existing_at_start} (omitidas)")
                self._log(f"   Total en la carpeta: {final_count}")
                if missing_tracks:
                    total_missing = len(missing_tracks)
                    self._log(
                        f"   ⚠️ No se pudieron descargar {total_missing} canciones:"
                    )
                    for track in missing_tracks[:10]:
                        self._log(
                            f"      - {track.get('artists', '')} - "
                            f"{track.get('title', '')}"
                        )
                    if total_missing > 10:
                        self._log(f"      ... y {total_missing - 10} más")
                    self._download_finished(
                        True,
                        f"{new_downloaded} nuevas, {total_missing} pendientes",
                    )
                else:
                    self._download_finished(
                        True, f"{new_downloaded} nuevas, {final_count} en total"
                    )
            else:
                self._log(f"\n❌ spotdl terminó con código {returncode}")
                self._download_finished(False, f"Error (código {returncode})")

        except Exception as e:
            self._log(f"\n❌ Error: {e}")
            self._download_finished(False, str(e))
        finally:
            if spotdl_file_path:
                try:
                    Path(spotdl_file_path).unlink(missing_ok=True)
                except Exception:
                    pass
            self.download_process = None
            self.is_downloading = False

    def _process_spotdl_line(self, line, output_dir):
        """Procesar una línea de salida de spotdl (progreso + log)."""
        if not line:
            return
        self._spotdl_lines.append(line)
        self._log(f"   {line[:120]}")

        # Patrones de las líneas clave de spotdl para progreso y resumen
        found_re = re.compile(r'Found (\d+) songs? in .+\((Playlist|Album)\)')
        complete_re = re.compile(r'^(\d+)/(\d+) complete$')
        error_re = re.compile(r'Error downloading song (.+?)(?:\s*:|$)')

        # Detectar total de canciones desde la salida de spotdl
        m = found_re.search(line)
        if m and not self.total_tracks:
            self.total_tracks = int(m.group(1))

        # Progreso por "N/M complete"
        m = complete_re.match(line)
        if m:
            done, total = int(m.group(1)), int(m.group(2))
            self.progress_label.configure(text=f"Descargando {done}/{total}...")
            self._update_progress(done / max(total, 1))

        # Contar MP3s en disco como respaldo de progreso
        try:
            current_mp3s = len(list(Path(output_dir).glob("*.mp3")))
            with self.lock:
                self.mp3_count = current_mp3s
            if self.total_tracks and self.total_tracks > 0:
                self._update_progress(current_mp3s / self.total_tracks)
        except Exception:
            pass

    def _download_finished(self, success, message):
        """Callback cuando termina la descarga."""
        self.last_result = (bool(success), message)
        self.is_downloading = False
        self.download_process = None
        self._update_progress(1.0 if success else self.progress_bar.get())
        self._log(f"\n{'✅ Completado' if success else '❌ Error'}: {message}")

        # Actualizar botón
        self.download_btn.configure(
            text="⬇️ Descargar Playlist",
            state="normal",
            fg_color="#1DB954",
            hover_color="#158A3E"
        )
        self.progress_label.configure(
            text=message,
            text_color="#0f0" if success else "#f44"
        )

    # ── Acciones UI ──
    def _start_download(self):
        """Iniciar la descarga."""
        url = self.url_entry.get().strip()
        output_dir = self.download_dir.get().strip()

        # Validaciones
        if not url:
            messagebox.showerror("Error", "Por favor, introduce la URL de la playlist de Spotify.")
            return

        if not url.startswith("http"):
            messagebox.showerror("Error", "La URL debe empezar con http:// o https://")
            return

        if not output_dir:
            messagebox.showerror("Error", "Por favor, selecciona una carpeta de descarga.")
            return

        if self.is_downloading:
            messagebox.showinfo("Info", "Ya hay una descarga en curso.")
            return

        # Validar URL de Spotify
        if "spotify.com" not in url and "open.spotify.com" not in url:
            messagebox.showerror("Error", "La URL debe ser de Spotify (open.spotify.com)")
            return

        # Resetear estado y desactivar botón INMEDIATAMENTE
        self.is_downloading = True
        self.mp3_count = 0
        self.total_tracks = 0
        self.failed_tracks = []

        # Escanear MP3s ya existentes en la carpeta (reanudación)
        existing = self._count_existing_mp3s(output_dir)
        self.existing_mp3s = existing

        self.download_btn.configure(
            text="⏳ Descargando...",
            state="disabled",
            fg_color="#2D2D2D",
            hover_color="#3D3D3D"
        )
        self._log("=" * 60)
        self._log(f"🚀 Iniciando descarga...")
        self._log(f"   Carpeta: {output_dir}")
        if existing > 0:
            self._log(f"   ♻️ Ya hay {existing} MP3s en la carpeta — "
                      f"spotdl omitirá los que ya existen y bajará solo los nuevos")
        self._update_progress(0)
        self.progress_label.configure(text="Descargando...", text_color="#FFA500")

        # Lanzar en hilo separado (incluye obtener track count)
        self.download_thread = threading.Thread(
            target=self._download_worker,
            args=(url, output_dir),
            daemon=True
        )
        self.download_thread.start()

    def _log(self, message):
        """Escribir en el log de la UI y en el fichero de registro."""
        if self._log_fh:
            try:
                with self.lock:
                    self._log_fh.write(
                        time.strftime("[%H:%M:%S] ") + str(message) + "\n"
                    )
                    self._log_fh.flush()
            except Exception:
                pass

        def append():
            self.log_text.configure(state="normal")
            self.log_text.insert("end", message + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        self.after(0, append)

    def _update_progress(self, value):
        """Actualizar barra de progreso."""
        def update():
            self.progress_bar.set(min(1.0, max(0.0, value)))
        self.after(0, update)


def _run_cli_download(spotdl_file, output_dir, log_file):
    """Modo CLI oculto para probar el bundle frozen sin GUI.

    Uso: SpotifyDownloader.exe --run-spotdl-cli <tracks.spotdl> <out_dir> <log>
    """
    os.makedirs(output_dir, exist_ok=True)

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg and getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        for base in (exe_dir, os.path.join(exe_dir, "_internal")):
            candidate = os.path.join(
                base, "ffmpeg.exe" if IS_WINDOWS else "ffmpeg"
            )
            if os.path.isfile(candidate):
                ffmpeg = candidate
                break

    args = [
        spotdl_file,
        "--audio", "youtube-music",
        "--format", "mp3",
        "--headless",
        "--simple-tui",
        "--respect-skip-file",
        "--output", os.path.join(output_dir, "{artist} - {title}"),
    ]
    if ffmpeg:
        args += ["--ffmpeg", ffmpeg]

    with open(log_file, "w", encoding="utf-8", buffering=1) as fh:
        def emit(line):
            fh.write(line + "\n")

        emit(f"__ARGS__ {args}")
        try:
            code = _run_spotdl_in_process(args, emit)
            emit(f"__EXIT__ {code}")
        except Exception as exc:
            import traceback
            emit(f"__EXIT__ 1 {exc}")
            emit(traceback.format_exc())


def _run_download_cli(url, output_dir, log_file):
    """Modo oculto para probar la descarga completa del bundle frozen.

    Uso: SpotifyDownloader.exe --run-download-cli <url> <out_dir> <log>
    """
    import time as _time

    app = SpotifyDownloader()
    app.withdraw()

    try:
        if app._log_fh:
            app._log_fh.close()
    except Exception:
        pass
    fh = open(log_file, "w", encoding="utf-8", buffering=1)
    app._log_fh = fh
    app._log_path = Path(log_file)

    def start():
        app.is_downloading = True
        app.download_thread = threading.Thread(
            target=app._download_worker,
            args=(url, output_dir),
            daemon=True,
        )
        app.download_thread.start()
        app.after(300, poll)

    def poll():
        # mainloop sigue vivo: los self.after del worker funcionan como en la app
        if app.is_downloading:
            app.after(300, poll)
            return
        fh.write(f"__RESULT__ {app.last_result}\n")
        fh.flush()
        app.after(0, app.quit)

    app.after(200, start)
    deadline = _time.time() + 1800

    def hard_timeout():
        if _time.time() >= deadline and app.is_downloading:
            fh.write("__RESULT__ TIMEOUT\n")
            fh.flush()
            app.quit()
        elif app.is_downloading:
            app.after(1000, hard_timeout)

    app.after(1000, hard_timeout)
    app.mainloop()

    try:
        app.destroy()
    except Exception:
        pass
    try:
        fh.close()
    except Exception:
        pass


def main():
    # Modos ocultos para probar el runner dentro del .exe frozen:
    #   SpotifyDownloader.exe --run-spotdl-cli <tracks.spotdl> <out_dir> <log>
    #   SpotifyDownloader.exe --run-download-cli <url> <out_dir> <log>
    if len(sys.argv) >= 5 and sys.argv[1] == "--run-spotdl-cli":
        _run_cli_download(sys.argv[2], sys.argv[3], sys.argv[4])
        return
    if len(sys.argv) >= 5 and sys.argv[1] == "--run-download-cli":
        _run_download_cli(sys.argv[2], sys.argv[3], sys.argv[4])
        return

    app = SpotifyDownloader()
    app.mainloop()


if __name__ == "__main__":
    main()
