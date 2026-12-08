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
        self.lock = threading.Lock()

        # Frame contenedor con padding (evita padx en columnconfigure)
        self._content_frame = customtkinter.CTkFrame(self, fg_color="transparent")
        self._content_frame.grid(row=1, column=0, sticky="nsew", padx=20, pady=10)
        self._content_frame.columnconfigure(0, weight=1)
        self._content_frame.columnconfigure(1, weight=0)

        # Widgets
        self._create_header()
        self._create_body()
        self._create_footer()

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

        # En modo frozen: buscar los binarios adjuntos junto al ejecutable
        if getattr(sys, "frozen", False):
            exe_dir = os.path.dirname(sys.executable)
            for base in [exe_dir, getattr(sys, "_MEIPASS", None)]:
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
        try:
            # Intentar obtener el número de tracks (en hilo secundario)
            self._log("🔍 Obteniendo información de la playlist...")
            self.total_tracks = self._get_spotify_track_count(url)
            if self.total_tracks:
                self._log(f"   Playlist detectada: ~{self.total_tracks} canciones")

            # Instalar dependencias si faltan
            deps_status = self._get_deps_status()
            missing = [name for name, info in deps_status.items() if not info["installed"]]
            if missing:
                self._log(f"\n📦 Instalando dependencias faltantes...")
                self._install_deps()

            # Verificar que spotdl esté disponible.
            # En modo frozen (PyInstaller), spotdl va empaquetado como módulo
            # Python y se ejecuta EN PROCESO (el launcher spotdl.exe del runner
            # lleva una ruta embebida a su Python que no existe en otros PCs,
            # así que preferimos siempre el modo en proceso cuando frozen).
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

            # Args de spotdl (comunes a ambos modos)
            # spotdl 4.x: no hay opción --output-dir; el directorio de salida se
            # obtiene del prefijo de ruta en --output (todo lo anterior a la plantilla).
            spotdl_args = [
                clean_url,
                "--audio", "youtube-music",
                "--format", "mp3",
                "--headless",
                "--simple-tui",
                "--respect-skip-file",
                "--use-official-api",
                "--output", os.path.join(output_dir, "{artist} - {title}"),
            ] + extra_args

            # Guardar todas las líneas de spotdl para el resumen final
            self._spotdl_lines = []

            if use_module:
                # ── Modo frozen: ejecutar spotdl en proceso ──
                # Redirigimos stdout/stderr a un pipe que lee este hilo,
                # igual que con el subprocess.
                import io
                import queue as _queue

                self._log("=" * 60)
                out_queue: "_queue.Queue" = _queue.Queue()

                def _run_spotdl():
                    """Ejecuta spotdl en proceso capturando su salida."""
                    old_argv = sys.argv
                    old_stdout = sys.stdout
                    old_frozen = getattr(sys, "frozen", False)
                    # signal.signal() solo funciona en el hilo principal; spotdl
                    # lo llama internamente, así que lo parcheamos a no-op.
                    import signal as _signal
                    old_signal = _signal.signal
                    _signal.signal = lambda *a, **kw: None

                    try:
                        # Diagnóstico: replicar exactamente lo que hace spotapi
                        try:
                            from curl_cffi.requests import Session as _TLS
                            from spotapi.client import generate_totp as _gen_totp, get_latest_totp_secret
                            _secret = get_latest_totp_secret()
                            self._log(f"   🔍 Diagnóstico secret: version={_secret[0]}, len={len(_secret[1])}")
                            _totp, _ver = _gen_totp()
                            self._log(f"   🔍 Diagnóstico TOTP: totp={_totp}, version={_ver}")

                            # Prueba 1: curl_cffi con chrome120 (como spotapi)
                            with _TLS(impersonate="chrome120") as _s:
                                _r = _s.get("https://open.spotify.com/api/token",
                                            params={"reason": "init", "productType": "web-player",
                                                    "totp": _totp, "totpVer": _ver, "totpServer": _totp},
                                            timeout=15)
                                self._log(f"   🔍 curl_cffi chrome120: status={_r.status_code}")

                            # Prueba 2: curl_cffi sin impersonate (TLS normal)
                            with _TLS() as _s:
                                _r1b = _s.get("https://open.spotify.com/api/token",
                                             params={"reason": "init", "productType": "web-player",
                                                     "totp": _totp, "totpVer": _ver, "totpServer": _totp},
                                             timeout=15)
                                self._log(f"   🔍 curl_cffi sin impersonate: status={_r1b.status_code}")

                            # Prueba 3: requests (OpenSSL normal, sin impersonate)
                            import requests as _req
                            _r2 = _req.get("https://open.spotify.com/api/token",
                                          params={"reason": "init", "productType": "web-player",
                                                  "totp": _totp, "totpVer": _ver, "totpServer": _totp},
                                          timeout=15)
                            self._log(f"   🔍 requests (OpenSSL): status={_r2.status_code}")
                            self._log(f"   🔍 Body completo: {_r2.text[:500]}")

                            # Prueba 4: primero ir a open.spotify.com para cookies, luego /api/token
                            _sess = _req.Session()
                            _r_home = _sess.get("https://open.spotify.com", timeout=15)
                            self._log(f"   🔍 GET open.spotify.com: status={_r_home.status_code}, cookies={len(_sess.cookies)}")
                            _r4 = _sess.get("https://open.spotify.com/api/token",
                                           params={"reason": "init", "productType": "web-player",
                                                   "totp": _totp, "totpVer": _ver, "totpServer": _totp},
                                           timeout=15)
                            self._log(f"   🔍 Con cookies previas: status={_r4.status_code}, body={_r4.text[:200]}")

                        except Exception as _diag_exc:
                            self._log(f"   ⚠️ Diagnóstico falló: {type(_diag_exc).__name__}: {_diag_exc}")

                        # "download" explícito como operación (si no, spotdl en
                        # modo frozen asume que quiere la web UI).
                        # Además neutralizamos sys.frozen: entry_point() llama a
                        # is_executable() y, si está frozen, arranca el servidor
                        # web de spotdl en vez de descargar.
                        sys.argv = ["spotdl", "download"] + spotdl_args
                        sys.frozen = False  # type: ignore[attr-defined]
                        self._log(f"   ▶ Ejecutando spotdl en proceso con args: {sys.argv[1:]}")
                        # Rich (la consola de spotdl) escribe a sys.stdout;
                        # lo redirigimos a un objeto que empuje líneas a la cola.
                        class _PipeWriter(io.TextIOBase):
                            def __init__(self, q):
                                self._q = q
                                self._buf = ""
                            def write(self, s):
                                self._buf += s
                                while "\n" in self._buf:
                                    line, self._buf = self._buf.split("\n", 1)
                                    self._q.put(line)
                                return len(s)
                            def flush(self):
                                pass
                        sys.stdout = _PipeWriter(out_queue)
                        from spotdl.console.entry_point import entry_point as _ep
                        try:
                            _ep()
                        except SystemExit:
                            pass
                    except Exception as exc:
                        # Capturar cualquier excepción del hilo y mostrarla en el log,
                        # si no se pierde en silencio.
                        import traceback
                        detail = str(exc)
                        if hasattr(exc, "error") and exc.error:
                            detail += f" | Detalle: {exc.error}"
                        self._log(f"   ❌ Error en spotdl: {detail}")
                        self._log(traceback.format_exc())
                    finally:
                        _signal.signal = old_signal
                        sys.argv = old_argv
                        sys.stdout = old_stdout
                        if old_frozen:
                            sys.frozen = True  # type: ignore[attr-defined]
                        else:
                            try:
                                del sys.frozen  # type: ignore[attr-defined]
                            except AttributeError:
                                pass
                        out_queue.put(None)  # señal de fin

                # NO daemon=True: el hilo debe vivir hasta que spotdl termine,
                # si no el ThreadPoolExecutor interno de spotdl se cierra antes
                # y da "cannot schedule new futures after shutdown".
                threading.Thread(target=_run_spotdl).start()

                while True:
                    try:
                        line = out_queue.get(timeout=0.5)
                    except _queue.Empty:
                        continue
                    if line is None:
                        break
                    self._process_spotdl_line(line, output_dir)

                returncode = 0
            else:
                # ── Modo script: ejecutar spotdl como subprocess ──
                cmd = [spotdl_path] + spotdl_args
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

                returncode = process.wait()

            # ── Resumen final (común a ambos modos) ──
            final_count = len(list(Path(output_dir).glob("*.mp3")))
            skipped_re = re.compile(r': Skipped$')
            error_re = re.compile(r'Error downloading song (.+?)(?:\s*:|$)')
            skipped = sum(1 for line in self._spotdl_lines if skipped_re.search(line))
            failed = [m.group(1) for line in self._spotdl_lines
                      if (m := error_re.match(line))]

            # Canciones nuevas = totales menos las que ya había al empezar
            new_downloaded = max(0, final_count - existing_at_start)

            self._log("=" * 60)
            if returncode == 0 or returncode is None:
                self._log(f"\n✅ ¡Descarga completada!")
                self._log(f"   Canciones nuevas descargadas: {new_downloaded}")
                if existing_at_start > 0:
                    self._log(f"   Ya existían de antes: {existing_at_start} (omitidas)")
                self._log(f"   Total en la carpeta: {final_count}")
                if failed:
                    self._log(f"   No encontradas en YouTube Music: {len(failed)}")
                    for track in failed[:5]:
                        self._log(f"      - {track}")
                    if len(failed) > 5:
                        self._log(f"      ... y {len(failed) - 5} más")
                self._download_finished(True, f"{new_downloaded} nuevas, {final_count} en total")
            else:
                self._log(f"\n❌ spotdl terminó con código {returncode}")
                self._download_finished(False, f"Error (código {returncode})")

        except Exception as e:
            self._log(f"\n❌ Error: {e}")
            self._download_finished(False, str(e))
        finally:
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
        """Escribir en el log de la UI."""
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


def main():
    app = SpotifyDownloader()
    app.mainloop()


if __name__ == "__main__":
    main()
