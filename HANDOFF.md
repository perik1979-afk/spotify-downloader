# Handoff — Spotify Downloader (customtkinter)

> Actualizado el 10 de diciembre de 2026.
> Windows está **resuelto y verificado** en el `.exe` empaquetado final.

## Estado actual

- **Build Windows `--onedir` probado de principio a fin**: descarga MP3 reales
  con spotdl, ffmpeg y deno dentro de la carpeta. No hace falta Python.
- **Álbum de prueba de 11 canciones: 11/11 descargadas** en el `.exe` final,
  incluida una canción que YouTube Music rechazaba por restricción de edad.
- **Sin ventanas negras**: monitorizado el proceso durante la descarga completa
  y no apareció ninguna ventana de consola de ffmpeg/deno.
- **ZIP entregable**:
  `C:\Users\perik\Desktop\SpotifyDownloader-Windows.zip`
  - Tamaño: **161.932.373 bytes (~154,4 MB)**.
  - SHA256: `465B51C8A80066396CC54BD932BEFA8836B256184219BBA3C3FED5A12AFFFC88`.
  - Contiene la carpeta `SpotifyDownloader/`. Hay que extraerla entera y
    ejecutar `SpotifyDownloader.exe` dentro. No mover solo el `.exe`.
  - Probado extraído en una ruta con espacios (`%TEMP%\spotify final test`):
    1 MP3 válido, exit 0, `__RESULT__ (True, ...)`.
- **README.md**: añadido con instrucciones para usuarios (descarga, uso,
  SmartScreen, credenciales, límites, resolución de problemas y build).
- **GitHub**: commit `fcd3cbe` subido a `main` y release pública `v1.0.0`
  publicada con el ZIP adjunto:
  <https://github.com/perik1979-afk/spotify-downloader/releases/tag/v1.0.0>.
  Descarga pública verificada sin token: HTTP 200 y 161.932.373 bytes.
- **Limitación importante**: sin credenciales propias, el embed público solo
  expone **100 canciones** por playlist/álbum. Para listas mayores hay que
  configurar credenciales de app con el botón ⚙️.

## Arreglos de la sesión del 10 de diciembre

### 1. Artistas con espacio duro (`\xa0`)

El embed de Spotify devuelve algunos artistas separados por **coma + espacio
duro**, por ejemplo:

```
"Elbow,\xa0Richard Hawley"
```

El código anterior hacía `split(", ")`, que no parte ese separador. El artista
quedaba como una sola cadena y spotdl buscaba:

```
Elbow, Richard Hawley - The Fix
```

…con un carácter invisible que impedía encontrar el vídeo correcto. Se añadió:

- `_clean_spotify_text()`: normaliza `\xa0`, `\u202f`, `\u2007`, `\u2060`,
  `\u200b`, marcas LTR/RTL y espacios repetidos.
- `_split_artists()`: separa por comas tolerando cualquier tipo de espacio.

Se aplica al leer el embed y al escribir el `.spotdl`. Resultado: "The Fix" se
descarga correctamente.

### 2. Segunda descarga en la misma sesión

spotdl guarda su cliente de Spotify en un singleton de clase. Al pulsar
**Descargar** dos veces en la misma ventana, la segunda pasada abortaba con:

```
SpotifyError: A spotify client has already been initialized
```

Se añadió `_reset_spotdl_client()`, que pone `SpotifyClient._instance = None`
(y `_use_official_api = False`) **antes y después** de cada pasada de spotdl en
proceso. También es necesario para el reintento automático, que ejecuta una
segunda pasada dentro del mismo proceso.

### 3. Canciones que no se descargan (reintento con YouTube)

Caso real: "Grounds for Divorce" (Elbow). YouTube Music devolvía un vídeo con
restricción de edad:

```
ERROR: [youtube] ...: Sign in to confirm your age.
AudioProviderError: YT-DLP download error
```

spotdl marcaba la canción como fallida y seguía. Solución:

- `_expected_mp3_path()` reproduce la plantilla y el saneado de spotdl
  (`{artist} - {title}.mp3`, primer artista, limpieza de `/?\*|<>`, comillas y
  dos puntos).
- `_missing_embed_tracks()` compara las canciones esperadas con los MP3 que hay
  en disco.
- `_download_worker` ejecuta una **primera pasada con `--audio youtube-music`**.
- Si faltan canciones, escribe un `.spotdl` solo con esas y hace una **segunda
  pasada con `--audio youtube`**. YouTube normal suele tener otra copia no
  restringida.
- El resumen final se basa en los ficheros reales, no en regex sobre el log, y
  lista las canciones que sigan pendientes.

### 4. Ventanas negras de ffmpeg/deno

En un `.exe` `--windowed` de PyInstaller no hay consola padre. Cada proceso de
consola hijo (ffmpeg al convertir cada MP3, deno al resolver YouTube) creaba su
propia ventana. Se añadió `_install_no_window_patch()`:

- envuelve `subprocess.Popen` para añadir `CREATE_NO_WINDOW`;
- envuelve `asyncio.create_subprocess_exec` igual;
- se instala antes de importar/ejecutar spotdl y se restaura en `finally`.

Verificado con un monitor Win32 que enumera ventanas `ConsoleWindowClass`
visibles: **0 ventanas nuevas** durante la descarga de 11 canciones.

### 5. `ffmpeg` en modo script

`_find_binary()` ahora busca también junto a `main.py` cuando no está frozen.
Así el `python main.py` usa el ffmpeg que `_install_deps()` acaba de copiar en
la raíz del repo, igual que hace el `.exe` con `_internal/`.

## Causa raíz del cuelgue original (confirmada)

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
   una función. **Ese parche se eliminó**; Proactor funciona en el hilo
   secundario.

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
4. Si alguna canción falta al terminar, reintenta solo esas con YouTube normal.
5. Si el embed falla y no hay credenciales, la app **aborta con un mensaje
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
  - resetea el singleton de `SpotifyClient` antes y después;
  - instala el parche `CREATE_NO_WINDOW` para ffmpeg/deno;
  - añade `_internal/` al `PATH` para que yt-dlp encuentre ffmpeg/deno;
  - ajusta `sys.argv` a `["spotdl", "download"] + args`;
  - pone `sys.frozen = False` para que spotdl no arranque su web UI;
  - restaura todo en `finally` y **devuelve el código de salida**.
- El hilo interno de spotdl sigue siendo **no daemon** para que su
  `ThreadPoolExecutor` no se cierre antes de tiempo.
- El reintento con YouTube usa el mismo runner y, por tanto, también en proceso.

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

## Pruebas realizadas

| Prueba | Resultado |
|--------|-----------|
| Embed de la playlist de 57 canciones | 57 canciones con título/artista/duración |
| Embed de canción suelta | 1 canción (Los Ronaldos) |
| Embed de álbum | 16 canciones |
| `.spotdl` de 3 canciones (Python) | 3/3 MP3, sin llamar a Spotify |
| Descarga completa en Python (`--run-download-cli`) | 1 MP3, `__RESULT__ (True, ...)` |
| Descarga completa en `.exe` frozen | 1 MP3, exit 0, `__RESULT__ (True, ...)` |
| Dos pasadas de spotdl en el mismo proceso | exit 0 y 0, sin error de singleton |
| Álbum Elbow de 11 canciones en Python | **11/11**, con reintento de "Grounds for Divorce" |
| Álbum Elbow de 11 canciones en `.exe` frozen | **11/11**, `__RESULT__ (True, ...)` |
| Ventanas de consola durante la descarga frozen | **0 ventanas nuevas** (monitor Win32) |
| ZIP final extraído en ruta con espacios | 1 MP3 válido, exit 0 |
| `py_compile main.py` | OK |

No se ha esperado a descargar las 57 canciones de la playlist grande para no
alargar las pruebas; sí se validaron el embed de 57 y descargas reales completas
del álbum de 11 en Python y en el `.exe` final.

## Estructura de `main.py` (mapa rápido)

| Zona | Función / sección | Qué hace |
|------|-------------------|----------|
| ~64 | `_app_data_dir`, `_load_config`, `_save_config` | Configuración en `%APPDATA%` |
| ~93 | `_spotify_http_get` | GET con User-Agent, certifi y timeout |
| ~116 | `_extract_spotify_entity` | URL/URI → `(playlist\|album\|track, id)` |
| ~133 | `_find_first_track_list`, `_find_embed_track_entity` | Extraer tracks del JSON del embed |
| ~166 | `_clean_spotify_text`, `_split_artists` | Normalizar espacios duros y separar artistas |
| ~186 | `_get_embed_tracks` | Lista pública sin credenciales (playlist/álbum/canción) |
| ~278 | `_write_spotdl_file` | Generar `.spotdl` con canciones ya resueltas |
| ~335 | `_expected_mp3_path`, `_missing_embed_tracks` | Detectar canciones que faltan en disco |
| ~359 | `_reset_spotdl_client` | Evitar el singleton de SpotifyClient entre pasadas |
| ~374 | `_install_no_window_patch` | `CREATE_NO_WINDOW` para ffmpeg/deno |
| ~415 | `_run_spotdl_in_process` | Runner de spotdl en proceso (frozen) |
| ~504 | `SpotifyDownloader` | GUI customtkinter |
| ~758 | `_open_settings` | Ventana de credenciales propias |
| ~1048 | `_find_binary`, `_get_deps_status` | Binarios/módulos en PATH, `_internal` y junto a `main.py` |
| ~1337 | `_download_worker` | Worker: embed → `.spotdl` → spotdl → reintento → resumen |
| ~1662 | `_process_spotdl_line` | Progreso `N/M complete`, conteo de MP3s |
| ~1696 | `_download_finished` | Estado final y resumen |
| ~1803 | `_run_cli_download`, `_run_download_cli` | Modos ocultos de prueba |
| ~1909 | `main()` | GUI normal o modos ocultos |

## Workflow de GitHub

- `.github/workflows/build-windows.yml` construye `--onedir` en
  `windows-latest`, descarga ffmpeg/deno y sube `dist/SpotifyDownloader/`.
- Incluye `--collect-all spotdl`, `pykakasi`, `curl_cffi`, `spotapi`,
  `spotipy`, `--collect-data ytmusicapi` y `certifi`.
- El artifact del CI caduca y requiere cuenta de GitHub. Para descarga pública
  se publica el ZIP validado como **asset de la Release** `v1.0.0`.
- (Opcional, futuro) añadir un smoke test al workflow con `--run-download-cli`
  y adjuntar el ZIP a la release automáticamente.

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

1. (Hecho) Commit/push de `main.py`, `README.md`, `HANDOFF.md` y `.gitignore`.
2. (Hecho) Release `v1.0.0` con el ZIP adjunto como asset público.
3. (Hecho) Descarga del asset sin autenticación verificada (HTTP 200).
4. (Diferido) Probar el flujo nuevo en macOS y regenerar el DMG.
5. (Opcional) Smoke test y adjunto automático del ZIP en el workflow.
6. Revocar el token clásico de GitHub usado para publicar.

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
| 11 | Cuelgue tras `Processing query` | Resuelto con embed + `.spotdl` |
| 12 | "The Fix" no se encontraba | Normalizar coma + espacio duro (`\xa0`) |
| 13 | `A spotify client has already been initialized` | Reset del singleton entre pasadas |
| 14 | Canciones restringidas por edad no se bajaban | Reintento automático con `--audio youtube` |
| 15 | Una ventana negra por cada MP3 | `CREATE_NO_WINDOW` en subprocess/asyncio |
| 16 | Faltaban canciones sin aviso claro | Resumen basado en MP3 reales + lista de pendientes |

## Contexto del usuario

- PC Windows: `C:/Users/Perik/Desktop/mp3 prueba` (carpeta de descarga).
- Playlist de prueba: `https://open.spotify.com/playlist/7hL20xnuyKseElZk3g7Dgy`
  (57 canciones actualmente).
- Álbum de prueba del bug: `https://open.spotify.com/album/25KJ3Be6nm3mvFOOKZU2TE`
  (Elbow, 11 canciones; fallaban "The Fix" y "Grounds for Divorce").
- No tiene VPN ni proxy.
- Está cansado de probar versiones → **evitar bucles de reconstrucción**; juntar
  cambios y pedir una sola prueba cuando haya un fix sustantivo.
- UI y log en español.
