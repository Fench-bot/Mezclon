@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Compilando DJ Inteligente

echo ============================================
echo   DJ Inteligente - compilacion
echo ============================================

REM --- 1. Buscar Python (instalarlo con winget si no esta)
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY ( where python >nul 2>nul && set "PY=python" )
if not defined PY (
    echo No encontre Python. Intentando instalarlo con winget...
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    echo.
    echo Python instalado. Cerra esta ventana y ejecuta build.bat de nuevo.
    pause
    exit /b 1
)

REM --- 2. Entorno virtual propio (no ensucia tu Python)
if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno virtual...
    %PY% -m venv .venv || goto :error
)
set "VPY=.venv\Scripts\python.exe"

REM --- 3. Dependencias (numpy, scipy, sounddevice, ffmpeg, yt-dlp, pyinstaller)
echo Instalando / actualizando dependencias...
%VPY% -m pip install --upgrade pip || goto :error
%VPY% -m pip install --upgrade -r requirements.txt || goto :error

REM --- 4. Compilar
echo Compilando...
%VPY% -m PyInstaller --noconfirm --clean --windowed --name DJ-Inteligente ^
  --collect-all imageio_ffmpeg --collect-all yt_dlp --collect-all sounddevice ^
  --hidden-import scipy.signal dj.py || goto :error

echo.
echo ============================================
echo   LISTO
echo   Programa: dist\DJ-Inteligente\DJ-Inteligente.exe
echo   Para compartirlo, copia la carpeta dist\DJ-Inteligente completa.
echo ============================================
start "" "dist\DJ-Inteligente"
pause
exit /b 0

:error
echo.
echo *** Algo fallo. Revisa el mensaje de arriba. ***
pause
exit /b 1
