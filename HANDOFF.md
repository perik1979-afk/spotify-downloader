# Handoff — Spotify Downloader (customtkinter)

> Documento de traspaso: todo el contexto del proyecto, las decisiones tomadas,
> los errores encontrados y su solución, y el estado actual. Léelo entero antes
> de tocar nada.

## Objetivo

App de escritorio (customtkinter) que descarga playlists de Spotify como MP3
vía spotDL/YouTube Music, empaquetada como `.dmg` (macOS) y carpeta `--onedir`
para Windows (~157 MB zip, ~352 MB descomprimido).

**Requisito clave**: el `.exe` de Windows debe funcionar en cualquier PC
**sin Python instalado**. El usuario lo ha probado ~10 veces y cada vez fallaba
por un error distinto. El objetivo actual es que funcione sin cuelgues.

## Estructura del repo

- `main.py` — fuente principal (GUI + lógica de descarga). ~1000 líneas.
- `.github/workflows/build-windows.yml` — workflow de GitHub Actions que
  construye el bundle Windows (`windows-latest`, Python 3.11, PyInstaller
  `--onedir`).
- `SpotifyDownloader.spec` — spec de PyInstaller para macOS (onefile + .app).

## Flujo de trabajo

1. Editar `main.py` (o el workflow) en Mac.
2. Commit + push a `main`. El workflow se dispara solo si hay cambios en
   `main.py` o `.github/workflows/**`.
3. Esperar ~4-5 min a que GitHub Actions termine.
4. Descargar el artifact y probarlo.

### Comandos útiles (Mac)

```bash
# Push (la rama no tiene upstream configurado):
cd /Users/casa/spotify-downloader && git add -A && git commit -m "..." \
  && git push https://x-access-token:<TOKEN>@github.com/perik1979-afk/spotify-downloader.git main

# Ver estado de los últimos runs:
curl -s -H "Authorization: token <TOKEN>" \
  "https://api.github.com/repos/perik1979-afk/spotify-downloader/actions/runs?per_page=2"

# Descargar el artifact del último run (⚠️ sustituir ARTIFACT_ID real, si no
# baja un zip de 142 bytes):
curl -sL -H "Authorization: token <TOKEN>" \
  -o ~/SpotifyDownloader_Windows.zip \
  "https://api.github.com/repos/perik1979-afk/spotify-downloader/actions/artifacts/<ID>/zip"

# Regenerar DMG macOS:
python3 -m PyInstaller --clean --name SpotifyDownloader --onefile main.py \
  && cp dist/SpotifyDownloader dist/SpotifyDownloader.app/Contents/MacOS/SpotifyDownloader \
  && rm -f ~/SpotifyDownloader.dmg \
  && hdiutil create -srcfolder dist/SpotifyDownloader.app -volname SpotifyDownloader -fs HFS+ -format UDZO ~/SpotifyDownloader.dmg
```

- GitHub user: `perik1979-afk`. Token clásico (scopes `repo, workflow`):
  `ghp_...` (está en el historial de comandos; el fine-grained
  `github_pat_11CXMPR6Y...` da 403, no usarlo).
- Repo: `perik1979-afk/spotify-downloader`, workflow id `445590531`
  ("Build Windows EXE").

## Decisiones de arquitectura (importantes)

### Ejecución de spotdl

- **Modo frozen (bundle)**: spotdl se ejecuta **en proceso** (se importa el
  módulo y se llama a `entry_point()`), nunca como subprocess con el
  `spotdl.exe` de pip, porque ese exe lleva shebang
  `#!C:\hostedtoolcache\windows\Python\3.11.9\x64\python.exe` y en el bundle
  no hay `python.exe` (solo `python311.dll`) → no puede ejecutarse solo.
- **Modo script (sin frozen)**: spotdl como subprocess (`spotdl_path`).

### Parches obligatorios al ejecutar spotdl en proceso

Estos parches están en `_run_spotdl()` de `main.py` y son críticos:

1. **`signal.signal` → no-op**: solo funciona en el hilo principal; spotdl lo
   llama internamente desde un hilo secundario. Se parchea antes de `_ep()`.
2. **`sys.argv = ["spotdl", "download"] + args`** y **`sys.frozen = False`**
   durante la ejecución, restaurados en `finally`. Sin esto, spotdl cree que es
   un ejecutable frozen y arranca su web UI en vez de descargar.
3. **Import correcto**: `from spotdl.console.entry_point import entry_point as _ep`
   (NO `from spotdl.console import entry_point`, que devuelve el módulo).
4. **Hilo sin `daemon=True`**: si es daemon, el executor interno de spotdl se
   cierra antes y da `cannot schedule new futures after shutdown`.
5. **`_PipeWriter`**: redirige stdout/stderr a una cola que lee el worker.
   Rich puede escribir con `\r` (barras de progreso) sin `\n`; el writer trata
   ambos como separadores para que las líneas lleguen al log.

### Data files del bundle (PyInstaller)

Todos los data files deben añadirse explícitamente al build:

- `--collect-all spotdl` (incluye pykakasi con sus 25 `.db`, verificado)
- `--collect-all curl_cffi`
- `--collect-all spotapi`
- `--collect-all spotipy`
- `--collect-data ytmusicapi` (18 ficheros `.mo` de locales, verificado)
- `--hidden-import certifi`
- Binarios: `ffmpeg.exe`, `deno.exe`, `spotdl.exe`

### `--use-official-api`

Añadido a los args de spotdl. Usa **spotipy** (API oficial con client_id/secret
hardcodeados en `spotdl/utils/config.py`: `5f573c9620494bae87890c0f08a60293` /
`212476d9b0f3472eaa762d90b19b0ba8`) en vez de spotapi (curl_cffi + TOTP).

**Razón**: desde el PC del usuario, el endpoint `https://open.spotify.com/api/token`
de spotapi devuelve **400 Unauthorized request** con las 3 librerías probadas
(curl_cffi chrome120, curl_cffi sin impersonate, requests/OpenSSL), incluso con
cookies previas. `GET https://open.spotify.com` sí devuelve 200. En macOS la
misma petición devuelve 200. El endpoint parece geo/restringido para su IP.
Issue upstream relacionado: Aran404/SpotAPI#38 (cambio TOTP/totpVer, 400).

Con `--use-official-api` el `BaseClientError` desapareció y la playlist se
procesa (`Processing query: ...` en el log). **Esto funcionó.**

### Proceso de descarga (spotdl 4.6.0)

- Playlist → `get_simple_songs()` → lista de ~90 songs.
- `download_multiple_songs()` crea tareas asyncio con semaphore (threads por
  defecto = 4). Cada tarea: búsqueda en YouTube Music + descarga vía yt-dlp +
  conversión ffmpeg.
- En Windows spotdl usa `asyncio.ProactorEventLoop()`; en macOS
  `asyncio.new_event_loop()` (SelectorEventLoop).

## Historia de errores y fixes (por orden)

| # | Error / síntoma | Fix |
|---|----------------|-----|
| 1 | `spotdl.exe` no arranca standalone | Ejecutar spotdl en proceso cuando frozen |
| 2 | `cannot schedule new futures after shutdown` | Hilo sin `daemon=True` |
| 3 | `signal.signal` falla en hilo secundario | Parche a no-op durante spotdl |
| 4 | `entry_point` devolvía módulo | Import `from spotdl.console.entry_point import entry_point` |
| 5 | Falta `pykakasi/data/*.db` (25 ficheros) | `--collect-all pykakasi` |
| 6 | Faltan `ytmusicapi/locales/*/LC_MESSAGES/base.mo` (18) | `--collect-data ytmusicapi` |
| 7 | Web UI de spotdl en frozen | Operación `"download"` explícita + `sys.frozen = False` |
| 8 | Falso "Faltan dependencias: yt-dlp" | `_get_deps_status()` detecta módulos embebidos vía `importlib.util.find_spec()`; `_install_deps()` no intenta pip en frozen |
| 9 | `BaseClientError: Could not get session auth tokens` (400 en `/api/token`) | `--use-official-api` (spotipy) — **resuelto** |
| 10 | spotipy no estaba en el bundle | `pip install spotipy` + `--collect-all spotipy` en workflow — **resuelto** |
| 11 | **"se queda bloqueado y no avanza"** tras "Processing query" | **EN CURSO** (ver sección siguiente) |

## Estado actual: el cuelgue

Síntoma: tras ver `Processing query: <url>` en el log, spotdl **no descarga
ningún MP3** y no avanza (+15 minutos). El DMG de macOS **sí funciona**.

### Hipótesis y fixes ya aplicados (esperando prueba)

1. **ProactorEventLoop** (Windows): puede colgarse en hilos secundarios sin
   consola. Fix: parchear `asyncio.ProactorEventLoop` → `SelectorEventLoop`
   durante la ejecución de spotdl (en `_run_spotdl`).
2. **deno/ffmpeg no encontrados**: yt-dlp busca junto al exe
   (`os.path.dirname(sys.executable)`), pero en el bundle onedir están en
   `_internal/`. Fix: añadir `_internal/` al `PATH` antes de ejecutar spotdl.
3. **Rich bufferiza con `\r`**: las barras de progreso no terminan con `\n` y
   se acumulan en `_PipeWriter._buf`. Fix: tratar `\r` como separador de línea.
4. **Heartbeat + monitoreo de MP3s**: cada 20s sin líneas, loguea "⏳ Siguiendo
   descargando..."; además cuenta MP3s en disco y muestra "🎵 N MP3 en la
   carpeta..." cuando cambia.

### Pendiente de probar

- El último bundle (run `48151270451`, artifact `16211271204`) tiene los 4
  fixes anteriores. **El usuario va a probarlo en otro PC con Windows.**
- Si sigue colgado: el siguiente paso es diagnóstico más fino dentro del flujo
  de spotdl (¿se cuelga en `get_simple_songs`, en la primera descarga, o en
  YouTube Music?).

## Estructura de main.py (mapa rápido)

| Línea aprox. | Función / sección | Qué hace |
|--------------|-------------------|----------|
| ~337 | `_find_binary(name)` | Busca binarios en PATH + rutas frozen (`exe_dir`, `_MEIPASS`, **`_internal/`**) |
| ~412 | `_get_deps_status()` | Detecta módulos embebidos vía `importlib.util.find_spec()` |
| ~440 | `_install_deps()` | pip install si faltan (no en frozen) |
| ~617 | `_download_worker(url, output_dir)` | Worker en hilo secundario: cuenta MP3s existentes, obtiene track count, lanza spotdl |
| ~639 | `use_module` / `spotdl_path` | Frozen → modo en proceso; script → subprocess |
| ~682 | `spotdl_args` | Args de spotdl (incluye `--use-official-api`, `--ffmpeg` explícito) |
| ~706 | `_run_spotdl()` | Ejecuta spotdl en proceso con todos los parches (signal, argv, frozen, ProactorEventLoop, PATH, _PipeWriter) |
| ~790 | Bucle de espera + heartbeat | Lee la cola, heartbeat 20s, monitoreo MP3s |
| ~816 | Modo subprocess | `Popen` con `spotdl_path` (solo sin frozen) |
| ~867 | Resumen final | Cuenta nuevas/existentes/fallidas, muestra resumen |
| ~903 | `_process_spotdl_line(line)` | Procesa cada línea: progreso "N/M complete", conteo MP3s |
| ~925 | `_start_download()` | Lanza el worker en hilo `daemon=True` |
| ~984 | `_log(message)` | Escribe en la UI vía `self.after(0, append)` (thread-safe) |

## Patrones de log de spotdl (para el resumen final)

- `Found N songs in … (Playlist|Album)` → total de canciones.
- `N/M complete` → progreso.
- `: Skipped` → canción ya existía.
- `Error downloading song …` → no encontrada en YouTube Music.
- `FFmpegError` → problema de ffmpeg.

## Contexto del usuario

- PC Windows: `C:/Users/Perik/Desktop/mp3 prueba` (carpeta de descarga).
- Playlist de prueba: ~90 canciones
  (`https://open.spotify.com/playlist/7hL20xnuyKseElZk3g7Dgy`).
- No tiene VPN ni proxy.
- Está cansado de probar versiones → **evitar bucles de reconstrucción**;
  juntar cambios y pedir una sola prueba cuando haya un fix sustantivo.
- UI y log en español.

## Próximos pasos (orden sugerido)

1. Probar el bundle actual en el otro PC con Windows (el usuario lo va a hacer).
2. Si sigue colgado: añadir diagnóstico fino dentro del flujo de spotdl
   (logs en `get_simple_songs`, primera canción, búsqueda YouTube Music).
3. Verificar `--use-official-api` end-to-end en macOS simulando frozen.
4. (Diferido) `.dmg` autocontenido (~100 MB) para macOS.

## Notas sueltas

- El zip onedir descomprimido pesa ~352 MB: `ffmpeg.exe` ~173 MB, `deno.exe`
  ~98 MB.
- `strings` sobre el `.exe` no muestra literales de `main.py` (van comprimidos
  en el PYZ); verificar cambios por fecha/tamaño del artifact.
- spotdl 4.6.0 depende de `spotipyfree`/`spotapi` (curl_cffi + pyotp) por
  defecto; `--use-official-api` cambia a spotipy (requests/OpenSSL).
- El endpoint `/api/token` da 400 desde la red del usuario con cualquier
  librería → se esquivó con `--use-official-api`.
