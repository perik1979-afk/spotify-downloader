# Spotify Downloader

Aplicación de escritorio con interfaz gráfica para **descargar playlists, álbumes
y canciones públicas de Spotify como MP3**, usando YouTube Music como fuente de
audio. Funciona en **Windows, macOS y Linux** sin necesidad de instalar Python ni
programas adicionales: todo lo necesario (spotdl, yt-dlp y ffmpeg) va incluido en
el paquete.

---

## ⬇️ Descargas

| Sistema | Archivo | Tamaño | Requisitos |
|---------|---------|--------|------------|
| 🪟 **Windows** 10/11 (64 bits) | `SpotifyDownloader-Windows.zip` | ~154 MB | Nada más |
| 🍎 **macOS** (Apple Silicon) | `SpotifyDownloader-macOS.dmg` | ~76 MB | Mac con chip M1 o superior, macOS 11+ |
| 🐧 **Linux** (x86_64) | `SpotifyDownloader-Linux.tar.gz` | ~100 MB | glibc 2.35+ (Ubuntu 22.04+, Debian 12+, Fedora 36+…), entorno gráfico |

Descarga desde la
[última versión en GitHub Releases](https://github.com/perik1979-afk/spotify-downloader/releases/latest).

**SHA256 de la versión 1.0.0:**

- `SpotifyDownloader-Windows.zip`:
  `465B51C8A80066396CC54BD932BEFA8836B256184219BBA3C3FED5A12AFFFC88`
- `SpotifyDownloader-macOS.dmg`:
  `0aff4b6912d6d02494ad6abc58a8ff8c96b04116c3d99f5d71f315a00eaf9184`
- `SpotifyDownloader-Linux.tar.gz`:
  `cb1f0c050bc6941f4676b614fc49aabbf8abd84b3fab2b8d3b76ef543b7bfc0c`

> ⚠️ **Macs Intel no están soportadas**: el DMG es para chips Apple Silicon
> (M1, M2, M3, M4 o superior). La versión Windows es para Windows 10/11 de
> 64 bits. La versión Linux es para **x86_64** (no ARM) con glibc 2.35+.

---

## Cómo se usa en Windows

1. Descarga `SpotifyDownloader-Windows.zip` desde
   [Releases](https://github.com/perik1979-afk/spotify-downloader/releases/latest).
2. **Extrae el ZIP completo** (clic derecho → *Extraer todo…*). No ejecutes el
   `.exe` desde dentro del ZIP.
3. Entra en la carpeta `SpotifyDownloader` y ejecuta **`SpotifyDownloader.exe`**.
4. Pega la URL de una playlist, álbum o canción de Spotify.
5. Elige la carpeta de descarga y pulsa **Descargar Playlist**.

### Aviso de Windows SmartScreen

El ejecutable no está firmado digitalmente. La primera vez, Windows puede
mostrar un aviso de SmartScreen:

> *Windows protegió tu PC* → **Más información** → **Ejecutar de todas formas**.

Es normal en aplicaciones empaquetadas con PyInstaller sin certificado de firma.

### Importante: no muevas solo el `.exe`

El paquete es del tipo **onedir**: el ejecutable necesita la carpeta `_internal`
que está a su lado (contiene Python, spotdl, ffmpeg, deno, etc.). Si mueves solo
`SpotifyDownloader.exe`, dejará de funcionar. Mueve o comparte siempre la carpeta
completa.

---

## Cómo se usa en macOS

1. Descarga `SpotifyDownloader-macOS.dmg` desde
   [Releases](https://github.com/perik1979-afk/spotify-downloader/releases/latest).
2. Abre el DMG y **arrastra `SpotifyDownloader` a la carpeta Aplicaciones**.
3. La primera vez, ábrela con **clic derecho → Abrir** (macOS la bloqueará
   porque la app no está firmada con una cuenta de desarrollador de Apple).
4. Pega la URL de una playlist, álbum o canción de Spotify.
5. Elige la carpeta de descarga y pulsa **Descargar Playlist**.

### Si macOS dice que la app está "dañada"

Es el aviso de Gatekeeper por no estar firmada. Abre la Terminal y ejecuta:

```bash
xattr -cr /Applications/SpotifyDownloader.app
```

Después ábrela normalmente (o de nuevo con clic derecho → Abrir).

### Qué va incluido en el DMG

- **spotdl** y **yt-dlp**: dentro de la app.
- **ffmpeg**: dentro de la app (binario estático; no hace falta Homebrew).
- **deno**: la app lo descarga sola la primera vez que hace falta (necesita
  conexión a internet, igual que para bajar la música).

---

## Cómo se usa en Linux

1. Descarga `SpotifyDownloader-Linux.tar.gz` y extráelo:

   ```bash
   tar -xzf SpotifyDownloader-Linux.tar.gz
   ```

2. Entra en la carpeta y ejecuta la app:

   ```bash
   cd SpotifyDownloader
   ./SpotifyDownloader
   ```

   Si no arranca, dale permisos primero y vuelve a intentarlo:

   ```bash
   chmod +x SpotifyDownloader
   ```

3. Pega la URL de una playlist, álbum o canción de Spotify.
4. Elige la carpeta de descarga y pulsa **Descargar Playlist**.

### Qué va incluido en el tar.gz

- **spotdl** y **yt-dlp**: dentro del paquete (carpeta `_internal`).
- **ffmpeg**: dentro del paquete (binario estático; no hace falta instalarlo).
- **deno**: la app lo descarga sola la primera vez que hace falta (necesita
  conexión a internet, igual que para bajar la música).

> Requiere **Linux x86_64** (64 bits) con **glibc 2.35 o superior**: Ubuntu
> 22.04+, Debian 12+, Fedora 36+, Linux Mint 21+… y un entorno gráfico (X11 o
> Wayland con XWayland). No funciona en Alpine/musl ni en Linux ARM.

---

## Qué hace

- Interfaz en español, sencilla: pegas una URL de Spotify, eliges una carpeta y
  pulsas **Descargar Playlist**.
- Acepta **playlists, álbumes y canciones sueltas** públicas de Spotify.
- Descarga el audio desde YouTube Music y lo convierte a **MP3** con ffmpeg.
- **Omite los MP3 que ya existen** en la carpeta, así puedes repetir la descarga
  sin volver a bajar lo que ya tienes.
- Si una canción falla con YouTube Music (por ejemplo, un vídeo con restricción
  de edad), la **reintenta automáticamente con YouTube normal**.
- Al terminar muestra cuántas canciones se han descargado y, si alguna no se
  encontró, la lista con las que quedaron pendientes.

## Requisitos

**Windows:**

- Windows 10 u 11 de 64 bits.
- Espacio libre: unos **400 MB** para la aplicación (ZIP ~154 MB, carpeta
  extraída ~353 MB), más el espacio de los MP3.

**macOS:**

- Mac con chip **Apple Silicon** (M1 o superior). No funciona en Macs Intel.
- macOS 11 (Big Sur) o posterior.
- Espacio libre: unos **100 MB** para la app, más el espacio de los MP3.

**Linux:**

- **x86_64** (64 bits). No funciona en Linux ARM.
- **glibc 2.35 o superior**: Ubuntu 22.04+, Debian 12+, Fedora 36+, Linux Mint 21+…
  (no compatible con Alpine/musl).
- Entorno gráfico (X11 o Wayland con XWayland).
- Espacio libre: unos **250 MB** para la app, más el espacio de los MP3.

**En todos:** conexión a Internet.

## Credenciales de Spotify (opcional)

Por defecto la app **no necesita credenciales**: lee la lista de canciones de la
página pública (embed) de Spotify. Ese modo funciona con playlists y álbumes
públicos de **hasta 100 canciones**.

Si tienes playlists más largas, puedes configurar credenciales propias de la API
de Spotify con el botón **⚙️** de la ventana:

1. Entra en <https://developer.spotify.com/dashboard> y crea una aplicación
   (es gratis).
2. Copia el **Client ID** y el **Client Secret**.
3. Pégalos en la ventana de configuración y pulsa **Guardar**.

Las credenciales se guardan **en texto plano** solo en tu equipo (ver
[Dónde quedan los archivos](#dónde-quedan-los-archivos)); no se suben a GitHub.
Con credenciales, las listas de más de 100 canciones se leen mediante la API
oficial de Spotify.

> Las **playlists privadas** requerirían iniciar sesión con tu cuenta de Spotify
> (OAuth de usuario). Eso todavía no está implementado.

## Limitaciones conocidas

- Solo listas **públicas** (o propias con credenciales de app para >100 canciones).
- El modo público sin credenciales está limitado a **100 canciones** por lista.
- Algunas canciones pueden no existir en YouTube/YouTube Music o estar
  bloqueadas por región/edad. La app las reintenta con YouTube y, si aun así no
  puede, las muestra en el resumen final.
- No se descarga audio directamente de Spotify: el audio procede de
  YouTube/YouTube Music a través de spotdl y yt-dlp.
- La app no tiene botón de cancelar durante una descarga. Si cierras la ventana,
  espera a que termine el proceso o ciérralo desde el Administrador de tareas
  (Windows), el Monitor de Actividad (macOS) o el monitor de sistema (Linux).
- No hay rotación de logs; si crece demasiado, puedes borrar el fichero de log
  (ver abajo).
- spotdl y yt-dlp van congelados dentro de la app: si YouTube cambia algo, puede
  hacer falta una versión nueva de la aplicación.

## Dónde quedan los archivos

- **MP3:** en la carpeta que elijas, con el formato `Artista - Título.mp3`.
- **Configuración:**
  - Windows: `%APPDATA%\SpotifyDownloader\config.json`
  - macOS: `~/Library/Application Support/SpotifyDownloader/config.json`
  - Linux: `~/.config/spotify-downloader/config.json` (o `$XDG_CONFIG_HOME`)
- **Log:**
  - Windows: `%APPDATA%\SpotifyDownloader\spotify-downloader.log`
  - macOS: `~/Library/Application Support/SpotifyDownloader/spotify-downloader.log`
  - Linux: `~/.config/spotify-downloader/spotify-downloader.log` (o `$XDG_CONFIG_HOME`)

## Problemas frecuentes

| Problema | Solución |
|----------|----------|
| SmartScreen bloquea el `.exe` (Windows) | *Más información* → *Ejecutar de todas formas*. |
| El `.exe` no arranca o da error de módulos | Asegúrate de haber extraído la carpeta completa y de que `_internal` está junto al `.exe`. |
| macOS no deja abrir la app | Clic derecho → *Abrir*; si dice "dañada", `xattr -cr /Applications/SpotifyDownloader.app`. |
| Linux: `Permission denied` al ejecutar | `chmod +x SpotifyDownloader` y vuelve a lanzarlo. |
| Linux: error de `GLIBC_2.xx` no encontrado | Tu distro es más antigua que Ubuntu 22.04; actualízala o usa un contenedor más reciente. |
| Linux: no abre ventana (servidor sin escritorio) | Necesita entorno gráfico (X11/Wayland). En servidores usa escritorio remoto o X11 forwarding. |
| No encuentra una canción | Mira el resumen final y el log; puede no estar disponible en YouTube en tu región. |
| Playlist de más de 100 canciones incompleta | Configura credenciales propias con **⚙️**. |
| Playlist privada | No soportado todavía (requiere login de usuario). |
| Quiero ver qué ha pasado | Abre el log (ver [Dónde quedan los archivos](#dónde-quedan-los-archivos)). |

## Cómo funciona (resumen técnico)

1. La app extrae el tipo y el ID de la URL de Spotify.
2. Lee la lista de canciones del **embed público** de Spotify
   (`https://open.spotify.com/embed/...`), sin usar la API compartida de spotdl
   (que sufre límites `429 QUOTA_EXCEEDED`).
3. Genera un fichero temporal `.spotdl` con las canciones ya resueltas.
4. Ejecuta **spotdl** con **yt-dlp** para buscar y descargar cada canción desde
   YouTube Music (o YouTube en el reintento).
5. Convierte el audio a MP3 con **ffmpeg** y le incrusta los metadatos.
6. Si alguna canción falta al terminar, reintenta solo esas con `--audio youtube`.

## Desarrollo

Requisitos: Python 3.11 y las dependencias del proyecto.

```bash
pip install customtkinter spotdl yt-dlp certifi spotipy
python main.py
```

### Construir la versión Windows

Hace falta PyInstaller y tener `ffmpeg.exe` y `deno.exe` en la raíz del
repositorio:

```powershell
pyinstaller --name SpotifyDownloader --windowed --onedir --clean --noconfirm `
  --add-binary "ffmpeg.exe;." --add-binary "deno.exe;." `
  --add-binary "spotdl.exe;." --hidden-import certifi `
  --collect-all spotdl --collect-all pykakasi --collect-data ytmusicapi `
  --collect-all curl_cffi --collect-all spotapi --collect-all spotipy main.py
```

El resultado queda en `dist\SpotifyDownloader\`. Comprime esa carpeta completa
para distribuirla. En el repositorio hay un workflow de GitHub Actions
(`.github/workflows/build-windows.yml`) que genera el ZIP automáticamente.

### Construir la versión macOS

Con el script incluido (descarga el ffmpeg estático arm64 y monta el DMG):

```bash
./scripts/build-macos.sh
```

Genera `~/SpotifyDownloader-macOS.dmg`. Requisitos: Python 3.11, PyInstaller y
un Mac con Apple Silicon.

### Construir la versión Linux

Con el script incluido (descarga el ffmpeg estático x64 y empaqueta el tar.gz):

```bash
./scripts/build-linux.sh
```

Genera `dist/SpotifyDownloader-Linux.tar.gz`. Requisitos: Python 3.10+ con
tkinter, PyInstaller y una distro con glibc 2.35+ (para máxima compatibilidad se
compila en Ubuntu 22.04). En el repositorio hay un workflow de GitHub Actions
(`.github/workflows/build-linux.yml`) que compila, prueba el flujo completo de la
app y adjunta el tar.gz al release automáticamente.

Hay más detalles de arquitectura, diagnóstico y pruebas en
[`HANDOFF.md`](HANDOFF.md).

También existen dos modos ocultos de prueba (sin interfaz):

```bash
SpotifyDownloader --run-spotdl-cli <tracks.spotdl> <carpeta_salida> <log>
SpotifyDownloader --run-download-cli <url_spotify> <carpeta_salida> <log>
```

(En Windows, `SpotifyDownloader.exe` con los mismos argumentos.)

## Créditos y aviso legal

Este proyecto se apoya en herramientas de terceros: [spotdl](https://github.com/spotDL/spotify-downloader),
[yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg](https://ffmpeg.org/),
[Deno](https://deno.com/) y [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter).
Cada una conserva su propia licencia. El DMG de macOS y el paquete de Linux
incluyen un binario estático de FFmpeg (GPL) y su licencia en
`LICENSE-ffmpeg.txt`.

La aplicación no aloja ni distribuye música: solo automatiza la descarga desde
YouTube/YouTube Music. Usa la herramienta únicamente con contenido que tengas
derecho a descargar y respeta las condiciones de servicio de Spotify, YouTube y
los derechos de autor aplicables. El autor no se responsabiliza del uso que se
haga de ella.

Este repositorio no incluye una licencia explícita; el código original queda a
disposición de quien lo consulte, sin garantías de ningún tipo.
