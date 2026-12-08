@echo off
REM build_windows.bat
REM Construye un ejecutable autónomo para Windows
REM Uso: build_windows.bat

echo 🪟 Construyendo app para Windows...
echo.

set APP_NAME=SpotifyDownloader
set SCRIPT_DIR=%~dp0
set DIST_DIR=%SCRIPT_DIR%dist_windows

REM Crear directorio de salida
if exist "%DIST_DIR%" rmdir /s /q "%DIST_DIR%"
mkdir "%DIST_DIR%"

REM Instalar PyInstaller si falta
python -m pip install pyinstaller --quiet 2>nul

REM Construir el ejecutable
echo 🔨 Compilando con PyInstaller...
cd "%SCRIPT_DIR%"

pyinstaller ^
    --name="%APP_NAME%" ^
    --windowed ^
    --onefile ^
    --clean ^
    --noconfirm ^
    main.py

REM Mover al directorio de dist
if exist "dist\%APP_NAME%.exe" (
    copy "dist\%APP_NAME%.exe" "%DIST_DIR%\" >nul
    echo.
    echo ✅ ¡Listo!
    echo    Archivo: %DIST_DIR%\%APP_NAME%.exe
    echo    Tamaño:
    dir "%DIST_DIR%\%APP_NAME%.exe" 2>nul | find "bytes"
) else (
    echo ❌ Error: no se encontro el ejecutable en dist\
    dir dist\ 2>nul
)

echo.
echo Presiona una tecla...
pause >nul
