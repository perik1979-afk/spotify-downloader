@echo off
REM ============================================================
REM  setup-ollama.bat - Instala los dos modelos de IA local
REM  (ThinkPad L15 Gen 2 - i5-1135G7 / 32 GB)
REM
REM  Uso: doble clic, o desde cmd:  setup-ollama.bat
REM ============================================================

echo.
echo  ============================================
echo   IA Local - ThinkPad L15 Gen 2
echo   Modelos: qwen3-coder (agente/codigo) + qwen3 (general)
echo  ============================================
echo.

REM --- 1. Comprobar que ollama esta instalado -----------------
where ollama >nul 2>nul
if %errorlevel% neq 0 (
    echo  [!] Ollama no esta en el PATH.
    echo      Descargalo de https://ollama.com/download/windows
    echo      Instalalo y vuelve a ejecutar este script.
    pause
    exit /b 1
)

echo  [*] Ollama detectado:
ollama --version
echo.

REM --- 2. Variables de entorno (nivel usuario) ----------------
REM  OLLAMA_CONTEXT_LENGTH : un agente necesita contexto grande,
REM                          por defecto ollama lo limita a ~4K.
REM  OLLAMA_IGPU_ENABLE    : fuerza a usar la iGPU Iris Xe
REM                          (ollama la descarta por defecto).
echo  [*] Ajustando variables de entorno...

setx OLLAMA_CONTEXT_LENGTH 65536 >nul
if %errorlevel% equ 0 echo      OK: OLLAMA_CONTEXT_LENGTH=65536

setx OLLAMA_IGPU_ENABLE 1 >nul
if %errorlevel% equ 0 echo      OK: OLLAMA_IGPU_ENABLE=1

echo.
echo  [!] IMPORTANTE: cierra y vuelve a abrir ollama
echo      (o reinicia el PC) para que surtan efecto.
echo.

REM --- 3. Descargar modelos -----------------------------------
echo  [*] Descargando qwen3-coder:30b-a3b-q4_K_M (19 GB)...
ollama pull qwen3-coder:30b-a3b-q4_K_M
if %errorlevel% neq 0 echo      [!] Fallo la descarga del modelo coder.

echo.
echo  [*] Descargando qwen3:30b-a3b (19 GB)...
ollama pull qwen3:30b-a3b
if %errorlevel% neq 0 echo      [!] Fallo la descarga del modelo general.

echo.
echo  ============================================
echo   Listo. Prueba con:
echo     ollama run qwen3-coder:30b-a3b-q4_K_M "escribe una funcion en Python que valide emails"
echo     ollama run qwen3:30b-a3b "cuentame un dato curioso sobre la historia de Roma"
echo  ============================================
echo.
pause
