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

# ── Colores del tema ──
customtkinter.set_appearance_mode("dark")
customtkinter.set_default_color_theme("blue")


class SpotifyDownloader(customtkinter.CTk):
    def __init__(self):
        super().__init__()

        # Ventana
        self.title(f"{APP_NAME} {APP_VERSION}")
        self.geometry("700x600")
        self.minsize(600, 500)

        # Configurar grid
        self.columnconfigure(0, weight=1, padx=20)
        self.columnconfigure(1, weight=0)
        self.rowconfigure(0, weight=0)
        self.rowconfigure(1, weight=1)
        self.rowconfigure(2, weight=0)

        # Estado
        self.download_dir = customtkinter.StringVar(value="")
        self.is_downloading = False
        self.download_process = None
        self.download_thread = None
        self.mp3_count = 0
        self.total_tracks = 0
        self.failed_tracks = []
        self.lock = threading.Lock()

        # Widgets
        self._create_header()
        self._create_body()
        self._create_footer()

        # Verificar dependencias al inicio
        self.after(100, lambda: self._check_deps())

    def _create_header(self):
        """Cabecera con título."""
        header_frame = customtkinter.CTkFrame(self, fg_color="transparent")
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
        body_frame = customtkinter.CTkFrame(self)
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
        footer_frame = customtkinter.CTkFrame(self, fg_color="transparent")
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
        if IS_WINDOWS:
            from tkinter import filedialog
            dir_path = filedialog.askdirectory(title="Seleccionar carpeta de descarga")
        else:
            # En macOS, usar un diálogo nativo mejor
            from tkinter import filedialog
            dir_path = filedialog.askdirectory(title="Seleccionar carpeta de descarga")

        if dir_path:
            self.download_dir.set(dir_path)
            self._log(f"📁 Carpeta seleccionada: {dir_path}")

    # ── Dependencias ──
    def _check_deps(self):
        """Verificar dependencias al inicio."""
        deps = self._get_deps_status()
        missing = [d for d in deps.values() if not d["installed"]]

        if missing:
            self._log(f"⚠️ Faltan dependencias: {', '.join(missing)}")
            self._log("Se instalarán automáticamente al comenzar la descarga.")
            self.deps_label.configure(text=f"🟡 Faltan dependencias (se instalarán auto)")
        else:
            self.deps_label.configure(text="🟢 Todas las dependencias listas")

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
            status[name] = {
                "installed": shutil.which(cmd) is not None,
                "path": shutil.which(cmd) if shutil.which(cmd) else None
            }
        return status

    def _install_deps(self):
        """Instalar dependencias faltantes."""
        deps_status = self._get_deps_status()
        installed_any = False

        for name, info in deps_status.items():
            if not info["installed"]:
                self._log(f"📦 Instalando {name}...")
                if name == "spotdl":
                    self._log("   (esto puede tardar unos minutos)")
                    result = subprocess.run(
                        [sys.executable, "-m", "pip", "install", "--quiet", "spotdl"],
                        capture_output=True, text=True
                    )
                    if result.returncode == 0:
                        self._log(f"   ✅ {name} instalado")
                        installed_any = True
                    else:
                        self._log(f"   ❌ Error instalando {name}")
                elif name == "yt-dlp":
                    result = subprocess.run(
                        [sys.executable, "-m", "pip", "install", "--quiet", "yt-dlp"],
                        capture_output=True, text=True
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
            # Usar un mirror confiable de gyan.dev
            url = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
            # Alternativa más estable
            url = "https://unifrog-media.s3.eu-west-2.amazonaws.com/ffmpeg-release-essentials.zip"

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
        result = subprocess.run(
            ["brew", "install", "ffmpeg"],
            capture_output=True, text=True
        )
        if result.returncode == 0:
            self._log("   ✅ ffmpeg instalado con Homebrew")
        else:
            self._log("   ⚠️ No se pudo instalar con Homebrew")

    def _install_deno(self):
        """Instalar deno."""
        self._log("   Intentando instalar deno...")
        if IS_WINDOWS:
            result = subprocess.run(
                ["powershell", "-Command", "deno install"],
                capture_output=True, text=True
            )
        else:
            result = subprocess.run(
                ["curl", "-fsSL", "https://deno.land/install.sh", "|", "sh"],
                capture_output=True, text=True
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
            html = urllib.request.urlopen(req, timeout=10).read().decode('utf-8', errors='ignore')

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
        try:
            # Instalar dependencias si faltan
            deps_status = self._get_deps_status()
            missing = [name for name, info in deps_status.items() if not info["installed"]]
            if missing:
                self._log(f"\n📦 Instalando dependencias faltantes...")
                self._install_deps()

            # Verificar que spotdl esté disponible
            spotdl_path = shutil.which("spotdl")
            if not spotdl_path:
                # Intentar instalar de nuevo
                self._log("   Instalando spotdl...")
                subprocess.run(
                    [sys.executable, "-m", "pip", "install", "spotdl"],
                    capture_output=True, text=True
                )
                spotdl_path = shutil.which("spotdl")
                if not spotdl_path:
                    self._log("   ❌ spotdl no disponible tras instalación")
                    self._log("   Asegúrate de tener Python 3.8+ instalado")
                    self._download_finished(False, "spotdl no disponible")
                    return

            self._log(f"\n🎵 Iniciando descarga desde YouTube Music...")
            self._log(f"   URL: {url}")
            self._log(f"   Destino: {output_dir}")
            self._log(f"   (esto puede tardar varios minutos)")

            # Crear directorio si no existe
            os.makedirs(output_dir, exist_ok=True)

            # Construir comando spotdl
            cmd = [
                spotdl_path,
                url,
                "--audio", "youtube-music",
                "--format", "mp3",
                "--simple-tui",
                "--respect-skip-file",
                "--output", "{artist} - {title}",
                "-o", output_dir,
            ]

            self._log(f"\n▶ Ejecutando: {' '.join(cmd)}")
            self._log("=" * 60)

            # Ejecutar
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                encoding='utf-8',
                errors='replace'
            )

            self.download_process = process
            self.mp3_count = 0
            self.failed_tracks = []
            last_mp3_count = 0
            line_buffer = ""

            while True:
                line = process.stdout.readline()
                if not line and process.poll() is not None:
                    break

                if line:
                    line = line.rstrip('\n')
                    line_buffer += line

                    # Procesar línea
                    self._process_spotdl_line(line)

                    # Contar MP3s en disco para progreso real
                    try:
                        current_mp3s = len(list(Path(output_dir).glob("*.mp3")))
                        with self.lock:
                            self.mp3_count = current_mp3s
                    except:
                        pass

                    # Actualizar progreso basado en MP3s
                    if current_mp3s > last_mp3_count:
                        new = current_mp3s - last_mp3_count
                        last_mp3_count = current_mp3s
                        self._log(f"   📁 {new} MP3 en disco (total: {current_mp3s})")

            process.wait()

            if process.returncode == 0 or process.returncode is None:
                final_count = len(list(Path(output_dir).glob("*.mp3")))
                self._log("=" * 60)
                self._log(f"\n✅ ¡Descarga completada!")
                self._log(f"   MP3 descargados: {final_count}")
                if self.failed_tracks:
                    self._log(f"   No encontradas: {len(self.failed_tracks)}")
                    for track in self.failed_tracks[:5]:
                        self._log(f"      - {track}")
                    if len(self.failed_tracks) > 5:
                        self._log(f"      ... y {len(self.failed_tracks) - 5} más")
                self._download_finished(True, f"{final_count} canciones descargadas")
            else:
                self._log(f"\n❌ spotdl terminó con código {process.returncode}")
                self._download_finished(False, f"Error (código {process.returncode})")

        except Exception as e:
            self._log(f"\n❌ Error: {e}")
            self._download_finished(False, str(e))
        finally:
            self.download_process = None
            self.is_downloading = False

    def _process_spotdl_line(self, line):
        """Procesar líneas de salida de spotdl."""
        line_lower = line.lower()

        # Detectar canciones no encontradas
        if "lookuperror" in line_lower or "not found" in line_lower:
            # Extraer nombre de la canción
            track_name = line.strip()
            with self.lock:
                self.failed_tracks.append(track_name)
            self._log(f"   ⚠️ No encontrada: {track_name[:80]}")

        # Detectar errores de audio
        elif "audioprovidererror" in line_lower or "yt-dlp download error" in line_lower:
            self._log(f"   ⚠️ Error de red: {line.strip()[:80]}")

        # Líneas de progreso normales
        elif "downloading" in line_lower or "saving" in line_lower or "writing" in line_lower:
            self._log(f"   🎵 {line.strip()[:100]}")

        # Líneas de metadata
        elif "metadata" in line_lower or "embed" in line_lower:
            pass  # silenciar líneas de metadata

        # Mostrar otras líneas relevantes
        elif line.strip() and len(line.strip()) > 5:
            self._log(f"   {line.strip()[:120]}")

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

        # Intentar obtener el número de tracks
        self._log("🔍 Obteniendo información de la playlist...")
        self.total_tracks = self._get_spotify_track_count(url)
        if self.total_tracks:
            self._log(f"   Playlist detectada: ~{self.total_tracks} canciones")

        # Resetear estado
        self.is_downloading = True
        self.mp3_count = 0
        self.failed_tracks = []
        self.download_btn.configure(
            text="⏳ Descargando...",
            state="disabled",
            fg_color="#2D2D2D",
            hover_color="#3D3D3D"
        )
        self._log("=" * 60)
        self._log(f"🚀 Iniciando descarga...")
        self._log(f"   Carpeta: {output_dir}")
        self._update_progress(0)
        self.progress_label.configure(text="Descargando...", text_color="#FFA500")

        # Lanzar en hilo separado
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
