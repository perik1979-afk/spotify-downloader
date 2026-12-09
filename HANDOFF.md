# Handoff — Spotify Downloader (customtkinter)

> Actualizado el 9 de diciembre de 2026 tras depurar y probar en un Windows real.
> El cuelgue de Windows está **resuelto y verificado** en el `.exe` empaquetado.

## Estado actual

- **Funciona en Windows**: el bundle `--onedir` descarga MP3 de verdad, con
  spotdl, ffmpeg y deno dentro de la carpeta (no hace falta Python).
- **Probado de principio a fin** con una URL de canción y con el `.exe`
  extraído en una ruta con espacios.
- **GUI estable**: la ventana arranca y se mantiene abierta.
- **ZIP listo para el usuario**:
  `C:\Users\perik\Desktop\SpotifyDownloader-Windows.zip` (~154 MB).
  Contiene la carpeta `SpotifyDownloader/`; hay que descomprimirla entera y
  ejecutar `SpotifyDownloader.exe` dentro. No mover solo el `.exe`.
- **Pendiente**: commit/push a GitHub (falta el token clásico `ghp_...`) y
  reconstruir el artifact con el workflow. El ZIP local ya está probado.

## Causa raíz del cuelgue (confirmada)

El síntoma era: tras `Processing query: <url>`, spotdl se quedaba vivo pero sin
descargar nada durante más de 15 minutos.

Con `py-spy` y captura de `stderr` se confirmó:

1. `--use-official-api` usa las credenciales compartidas de spotdl
   (`SpotifyClientCredentials`). Spotify responde:
   `429 QUOTA_EXCEEDED` con `Retry-After: 86400` (24 horas).
   spotipy/urllib3 se queda esperando/reintentando y la app parece colgada.
2. Las búsquedas de texto (`"artista - título"`) también acababan llamando a
   `spotapi`/`curl_cffi` y se colgaban en la red.
3. **No era** el `ProactorEventLoop` de Windows. El parche que lo sustituía por
   `SelectorEventLoop` provocaba además
   `TypeError: isinstance() arg 2 must be a type...` dentro de
   `spotdl/utils/ffmpeg.py`, porque spotdl hace
   `isinstance(loop, asyncio.ProactorEventLoop)` y lo habíamos convertido en
   una función. **Ese parche se ha eliminado**; Proactor funciona en el hilo
   secundario (probado con descarga real).

## Solución implementada

### Modo público (por defecto, sin credenciales)

1. La app lee la lista de canciones del **embed público** de Spotify:
   `https://open.spotify.com/embed/<tipo>/<id>`.
   - Funciona con playlist, álbum y **canción suelta** (para las canciones, el
     embed no trae `trackList`, pero sí una entidad `spotify:track`).
   - El embed de playlist/álbum muestra como máximo 100 canciones. Si se llega
     a 100, se avisa en el log y se recomienda configurar credenciales.
2. Genera un fichero temporal `.spotdl` con las canciones ya resueltas
   (título, artistas, URI, duración, explícito).
3. Ejecuta spotdl sobre ese `.spotdl`. spotdl carga los objetos `Song` del JSON
   y busca cada canción directamente en YouTube Music. **No consulta la API de
   Spotify**, así que no hay 429 ni espera de 24 h.
4. Si el embed falla y no hay credenciales, la app **aborta con un mensaje
   claro** y recomienda configurar credenciales. No cae en la API compartida
   bloqueada.

### Modo con credenciales propias (opcional)

- Botón ⚙️ en el pie de la ventana.
- Se guardan en `%APPDATA%\SpotifyDownloader\config.json`:
  `{"client_id": "...", "client_secret": "..."}`.
- Se usan si la playlist tiene más de 100 canciones o el embed falla. En ese
  caso spotdl recibe la URL + `--use-official-api`
  + `--client-id` + `--client-secret`.
  Las playlists privadas requerirían OAuth de usuario (no implementado).
- La ventana incluye botones **Probar**, **Guardar**, **Borrar** y **Cerrar**.
  Probar valida contra `https://accounts.spotify.com/api/token`.
- Con credenciales, si el embed devuelve menos de 100 canciones se sigue usando
  el embed (más rápido y sin gastar API); si devuelve 100, se usa la API oficial
  para no dejar canciones fuera.

### Log de diagnóstico

- Todo se escribe en `%APPDATA%\SpotifyDownloader\spotify-downloader.log`
  (UTF-8, con hora).
- También se captura `stderr` de spotdl, no solo `stdout` (el aviso 429 salía
  por stderr y antes no llegaba al log).

## Ejecución de spotdl dentro del bundle

- **Modo frozen (`.exe`)**: spotdl se importa y se ejecuta **en proceso**.
  El `spotdl.exe` de pip no sirve en otro PC porque su shebang apunta al Python
  del runner.
- **Modo script (sin frozen)**: spotdl se ejecuta como subproceso normal.
- `_run_spotdl_in_process()` (función de módulo, reutilizable):
  - redirige `stdout` y `stderr` a `_PipeWriter` (rich usa `\r`);
  - neutraliza `signal.signal` (spotdl lo llama desde un hilo secundario);
  - añade `_internal/` al `PATH` para que yt-dlp encuentre ffmpeg/deno;
  - ajusta `sys.argv` a `["spotdl", "download"] + args`;
  - pone `sys.frozen = False` para que spotdl no arranque su web UI;
  - restaura todo en `finally` y **devuelve el código de salida**.
- El hilo interno de spotdl sigue siendo **no daemon** para que su
  `ThreadPoolExecutor` no se cierre antes de tiempo.
- El parche de `ProactorEventLoop` se eliminó (ver causa raíz).

## Build local en Windows (probado)

Requisitos: Python 3.11, `pip install pyinstaller customtkinter spotdl yt-dlp
certifi spotipy`, y `ffmpeg.exe` + `deno.exe` en la raíz del repo (o descargarlos
como hace el workflow).

```powershell
$py = "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe"
$spotdl = "$env:LOCALAPPDATA\Programs\Python\Python311\Scripts\spotdl.exe"

& $py -m PyInstaller --name SpotifyDownloader --windowed --onedir --clean `
  --noconfirm --add-binary "ffmpeg.exe;." --add-binary "deno.exe;." `
  --add-binary "$spotdl;." --hidden-import certifi --collect-all spotdl `
  --collect-all pykakasi --collect-data ytmusicapi --collect-all curl_cffi `
  --collect-all spotapi --collect-all spotipy main.py
```

- Resultado: `dist\SpotifyDownloader\` (~353 MB; `_internal\ffmpeg.exe` ~173 MB,
  `_internal\deno.exe` ~101 MB).
- ZIP: comprimir la carpeta `dist\SpotifyDownloader` (queda ~154 MB).
- **Ojo**: PyInstaller sobrescribe `SpotifyDownloader.spec` (el spec de macOS).
  Si se construye con CLI, restaurarlo con `git checkout -- SpotifyDownloader.spec`.
  El workflow de Windows no usa ese spec.

## Modos ocultos de diagnóstico (para futuras pruebas)

El `.exe` (y `main.py`) aceptan dos modos que no abren la GUI normal:

```powershell
# 1) Probar solo el runner de spotdl con un fichero .spotdl ya generado
SpotifyDownloader.exe --run-spotdl-cli <tracks.spotdl> <out_dir> <log>

# 2) Probar la descarga completa (embed -> .spotdl -> spotdl) sin clics
SpotifyDownloader.exe --run-download-cli <url_spotify> <out_dir> <log>
```

El segundo escribe `__RESULT__ (True, '...')` al final del log si todo va bien.
Sirven para validar el bundle sin depender de la interfaz.

## Pruebas realizadas (9 dic 2026)

| Prueba | Resultado |
|--------|-----------|
| Embed de la playlist de 57 canciones | 57 canciones con título/artista/duración |
| Embed de canción suelta | 1 canción (Los Ronaldos) |
| Embed de álbum | 16 canciones |
| `.spotdl` de 3 canciones (Python) | 3/3 MP3, sin llamar a Spotify |
| Descarga completa en Python (`--run-download-cli`) | 1 MP3, `__RESULT__ (True, ...)` |
| Descarga completa en `.exe` frozen | 1 MP3, exit 0, `__RESULT__ (True, ...)` |
| `.exe` extraído del ZIP en ruta con espacios | 1 MP3, exit 0 |
| GUI frozen (dist y ZIP extraído) | Arranca y sigue viva a los 12 s |
| `py_compile main.py` | OK |

No se ha esperado a descargar las 57 canciones completas para no alargar la
prueba; sí se validó el embed de 57 y la descarga real de una canción en el
`.exe` final.

## Estructura de `main.py` (mapa rápido)

| Zona | Función / sección | Qué hace |
|------|-------------------|----------|
| ~64 | `_app_data_dir`, `_load_config`, `_save_config` | Configuración en `%APPDATA%` |
| ~93 | `_spotify_http_get` | GET con User-Agent, certifi y timeout |
| ~116 | `_extract_spotify_entity` | URL/URI → `(playlist\|album\|track, id)` |
| ~133 | `_find_first_track_list`, `_find_embed_track_entity` | Extraer tracks del JSON del embed |
| ~166 | `_get_embed_tracks` | Lista pública sin credenciales (playlist/álbum/canción) |
| ~254 | `_write_spotdl_file` | Generar `.spotdl` con canciones ya resueltas |
| ~303 | `_run_spotdl_in_process` | Runner de spotdl en proceso (frozen) |
| ~385 | `SpotifyDownloader` | GUI customtkinter |
| ~639 | `_open_settings` | Ventana de credenciales propias |
| ~926 | `_find_binary`, `_get_deps_status` | Binarios/módulos en PATH y `_internal` |
| ~1206 | `_download_worker` | Worker: embed → `.spotdl` → spotdl → resumen |
| ~1335 | Rama `use_module` | Frozen: hilo + `_run_spotdl_in_process` |
| ~1395 | Rama subprocess | Sin frozen: `spotdl.exe` |
| ~1482 | `_process_spotdl_line` | Progreso `N/M complete`, conteo de MP3s |
| ~1516 | `_download_finished` | Estado final y resumen |
| ~1623 | `_run_cli_download`, `_run_download_cli` | Modos ocultos de prueba |
| ~1729 | `main()` | GUI normal o modos ocultos |

## Workflow de GitHub

- `.github/workflows/build-windows.yml` construye `--onedir` en
  `windows-latest`, descarga ffmpeg/deno y sube `dist/SpotifyDownloader/`.
- Incluye `--collect-all spotdl`, `pykakasi`, `curl_cffi`, `spotapi`,
  `spotipy`, `--collect-data ytmusicapi` y `certifi`.
- El artifact no se ha vuelto a generar desde el fix (falta push). El ZIP local
  ya está probado; cuando haya token, hacer commit/push y probar **una sola vez**
  el artifact del workflow.

## Limitaciones y notas

- El embed público limita a 100 canciones por playlist/álbum. Para playlists
  mayores o si el modo público falla, credenciales propias (⚙️). Las playlists
  privadas requieren login de usuario (no soportado todavía).
- El `.exe` no está firmado: Windows SmartScreen puede avisar la primera vez.
- El bundle es `--onedir`: hay que conservar la carpeta `_internal/` junto al
  `.exe`. No distribuir el `.exe` suelto.
- `%APPDATA%\SpotifyDownloader\config.json` guarda credenciales en claro (es
  configuración local del usuario; no se sube a Git).
- El log puede crecer; no hay rotación.
- macOS: los cambios son multiplataforma, pero **no se han vuelto a probar en
  Mac** en esta sesión. El DMG usa su spec y su flujo propios; validar antes de
  publicarlo.
- La app no tiene botón de cancelar durante una descarga; si se cierra la
  ventana, el hilo interno no daemon puede mantener el proceso vivo hasta que
  spotdl termine. Usar el Administrador de tareas si hiciera falta.

## Próximos pasos

1. Entregar/probar el ZIP local (una sola prueba de usuario).
2. Conseguir el token clásico `ghp_...` y hacer commit/push.
3. Lanzar el workflow de Windows y probar el artifact una vez.
4. (Opcional) Añadir un smoke test al workflow con `--run-download-cli`.
5. (Diferido) Probar el flujo nuevo en macOS y regenerar el DMG.

## Historial resumido de errores

| # | Error / síntoma | Estado |
|---|-----------------|--------|
| 1 | `spotdl.exe` no arranca standalone en el bundle | Ejecutar spotdl en proceso (frozen) |
| 2 | `cannot schedule new futures after shutdown` | Hilo de spotdl no daemon |
| 3 | `signal.signal` falla en hilo secundario | Parche no-op durante spotdl |
| 4 | `entry_point` devolvía un módulo | Import correcto desde `spotdl.console.entry_point` |
| 5 | Faltaban datos de pykakasi / ytmusicapi | `--collect-all` / `--collect-data` |
| 6 | spotdl arrancaba su web UI en frozen | `sys.argv` con `download` + `sys.frozen = False` |
| 7 | Falso "faltan dependencias" | Detección de módulos embebidos con `importlib` |
| 8 | `BaseClientError` / 400 en spotapi | Se dejó de usar spotapi para listas públicas |
| 9 | `429 QUOTA_EXCEEDED`, espera de 24 h | Embed público + `.spotdl` (sin API) |
| 10 | `TypeError: isinstance()... ProactorEventLoop` | Eliminado el parche de Proactor |
| 11 | Cuelgue tras `Processing query` | **Resuelto y verificado en el `.exe`** |

## Contexto del usuario

- PC Windows: `C:/Users/Perik/Desktop/mp3 prueba` (carpeta de descarga).
- Playlist de prueba: `https://open.spotify.com/playlist/7hL20xnuyKseElZk3g7Dgy`
  (57 canciones actualmente).
- No tiene VPN ni proxy.
- Está cansado de probar versiones → **evitar bucles de reconstrucción**; juntar
  cambios y pedir una sola prueba cuando haya un fix sustantivo.
- UI y log en español.
