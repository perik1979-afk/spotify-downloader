# Spotify Downloader

Aplicación de escritorio con interfaz gráfica para **descargar playlists, álbumes
y canciones públicas de Spotify como MP3**, usando YouTube Music como fuente de
audio. Funciona en Windows sin necesidad de instalar Python ni programas
adicionales: todo lo necesario (spotdl, yt-dlp, ffmpeg y deno) va incluido en el
paquete.

> **Descarga directa (Windows):**
> [Última versión en GitHub Releases](https://github.com/perik1979-afk/spotify-downloader/releases/latest)
> → asset `SpotifyDownloader-Windows.zip` (~154 MB).
>
> SHA256 del ZIP de la versión 1.0.0:
> `465B51C8A80066396CC54BD932BEFA8836B256184219BBA3C3FED5A12AFFFC88`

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
- Guarda un **log de diagnóstico** en
  `%APPDATA%\SpotifyDownloader\spotify-downloader.log`.

## Cómo se usa (Windows)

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

## Requisitos

- Windows 10 u 11 de 64 bits.
- Conexión a Internet.
- Espacio libre: unos **400 MB** para la aplicación (el ZIP ocupa ~154 MB y la
  carpeta extraída ~353 MB), más el espacio de los MP3 que descargues.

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

Las credenciales se guardan en
`%APPDATA%\SpotifyDownloader\config.json` **en texto plano** (solo en tu PC; no
se suben a GitHub). Con credenciales, las listas de más de 100 canciones se leen
mediante la API oficial de Spotify.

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
  espera a que termine el proceso o ciérralo desde el Administrador de tareas.
- No hay rotación de logs; si crece demasiado, puedes borrar
  `%APPDATA%\SpotifyDownloader\spotify-downloader.log`.

## Dónde quedan los archivos

- **MP3:** en la carpeta que elijas, con el formato `Artista - Título.mp3`.
- **Configuración:** `%APPDATA%\SpotifyDownloader\config.json`.
- **Log:** `%APPDATA%\SpotifyDownloader\spotify-downloader.log`.

## Problemas frecuentes

| Problema | Solución |
|----------|----------|
| SmartScreen bloquea el `.exe` | *Más información* → *Ejecutar de todas formas*. |
| El `.exe` no arranca o da error de módulos | Asegúrate de haber extraído la carpeta completa y de que `_internal` está junto al `.exe`. |
| No encuentra una canción | Mira el resumen final y el log; puede no estar disponible en YouTube en tu región. |
| Playlist de más de 100 canciones incompleta | Configura credenciales propias con **⚙️**. |
| Playlist privada | No soportado todavía (requiere login de usuario). |
| Quiero ver qué ha pasado | Abre `%APPDATA%\SpotifyDownloader\spotify-downloader.log`. |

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

```powershell
pip install customtkinter spotdl yt-dlp certifi spotipy
python main.py
```

Para construir el `.exe` en Windows hace falta PyInstaller y tener `ffmpeg.exe`
y `deno.exe` en la raíz del repositorio:

```powershell
pyinstaller --name SpotifyDownloader --windowed --onedir --clean --noconfirm `
  --add-binary "ffmpeg.exe;." --add-binary "deno.exe;." `
  --add-binary "spotdl.exe;." --hidden-import certifi `
  --collect-all spotdl --collect-all pykakasi --collect-data ytmusicapi `
  --collect-all curl_cffi --collect-all spotapi --collect-all spotipy main.py
```

El resultado queda en `dist\SpotifyDownloader\`. Comprime esa carpeta completa
para distribuirla. Hay más detalles de arquitectura, diagnóstico y pruebas en
[`HANDOFF.md`](HANDOFF.md).

También existen dos modos ocultos de prueba (sin interfaz):

```powershell
SpotifyDownloader.exe --run-spotdl-cli <tracks.spotdl> <carpeta_salida> <log>
SpotifyDownloader.exe --run-download-cli <url_spotify> <carpeta_salida> <log>
```

## Créditos y aviso legal

Este proyecto se apoya en herramientas de terceros: [spotdl](https://github.com/spotDL/spotify-downloader),
[yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg](https://ffmpeg.org/),
[Deno](https://deno.com/) y [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter).
Cada una conserva su propia licencia.

La aplicación no aloja ni distribuye música: solo automatiza la descarga desde
YouTube/YouTube Music. Usa la herramienta únicamente con contenido que tengas
derecho a descargar y respeta las condiciones de servicio de Spotify, YouTube y
los derechos de autor aplicables. El autor no se responsabiliza del uso que se
haga de ella.

Este repositorio no incluye una licencia explícita; el código original queda a
disposición de quien lo consulte, sin garantías de ningún tipo.
