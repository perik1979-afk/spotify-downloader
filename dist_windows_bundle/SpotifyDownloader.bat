@echo off
chcp 65001 >nul 2>&1
title Spotify Downloader
echo ================================
echo   Spotify Downloader v1.0
echo ================================
echo.

REM Check if running as standalone or from extracted folder
set "SCRIPT_DIR=%~dp0"
if exist "%SCRIPT_DIR%_internal" (
    set "PYTHONPATH=%SCRIPT_DIR%_internal;%SCRIPT_DIR%"
    python "%SCRIPT_DIR%SpotifyDownloader.exe" %*
) else (
    python "%SCRIPT_DIR%main.py" %*
)
pause
