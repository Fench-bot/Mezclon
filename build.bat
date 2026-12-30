@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Compilando Mezclon

echo ============================================
echo   Mezclon - compilacion
echo ============================================

REM --- 1. Buscar Python (instalarlo con winget si no esta)
set "PY="
set "PYOK="
REM Preferimos Python 3.13/3.12/3.11: el Paquete IA (onnxruntime) todavia no tiene motor para versiones muy nuevas
where py >nul 2>nul && (
    for %%V in (3.13 3.12 3.11 3.14) do (
        if not defined PYOK ( py -%%V -c "import sys" >nul 2>nul && ( set "PY=py -%%V" & set "PYOK=1" ) )
    )
)
if not defined PY ( where py >nul 2>nul && set "PY=py -3" )
if not defined PY ( where python >nul 2>nul && set "PY=python" )
if not defined PYOK echo AVISO: no hay Python 3.11-3.14. Con una version mas nueva el Paquete IA no se podra instalar. Instala Python 3.13 (winget install -e --id Python.Python.3.13).
if not defined PY (
    echo No encontre Python. Intentando instalarlo con winget...
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    echo.
    echo Python instalado. Cerra esta ventana y ejecuta build.bat de nuevo.
    pause
    exit /b 1
)

REM --- 2. Entorno virtual propio (no ensucia tu Python). Si quedo uno creado con un Python demasiado nuevo, se rehace
if exist ".venv\Scripts\python.exe" if defined PYOK (
    ".venv\Scripts\python.exe" -c "import sys;sys.exit(0 if sys.version_info[:2]<=(3,14) else 1)" || (
        echo El entorno virtual usa un Python demasiado nuevo: lo rehago...
        rmdir /s /q .venv
    )
)
if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno virtual...
    %PY% -m venv .venv || goto :error
)
set "VPY=.venv\Scripts\python.exe"

REM --- 3. Dependencias (numpy, scipy, sounddevice, ffmpeg, yt-dlp, PySide6, Pillow, pyinstaller)
echo Instalando / actualizando dependencias...
%VPY% -m pip install --upgrade pip || goto :error
%VPY% -m pip install --upgrade -r requirements.txt || goto :error

REM --- 4. Compilar
echo Compilando...
%VPY% -m PyInstaller --noconfirm --clean --windowed --name Mezclon --icon assets\mezclon.ico ^
  --collect-all imageio_ffmpeg --collect-all yt_dlp --collect-all sounddevice --collect-submodules mezclon.qt ^
  --exclude-module tkinter ^
  --hidden-import scipy.signal --hidden-import segno --add-data "mezclon\fonts;mezclon\fonts" --paths . ^
  --copy-metadata numpy --copy-metadata scipy --copy-metadata sounddevice ^
  --copy-metadata imageio-ffmpeg --copy-metadata yt-dlp dj.py || goto :error

REM --- 4b. Autoprueba del .exe recien armado: si falta algo en el paquete, se corta aca
echo Probando el programa compilado...
start /wait "" "dist\Mezclon\Mezclon.exe" --selftest "%CD%\dist\selftest.txt"
if errorlevel 1 (
    type "dist\selftest.txt"
    goto :error
)

REM --- 5. Licencia junto al programa, paquete .zip y huella SHA-256 para verificar la descarga
copy /y LICENSE "dist\Mezclon\LICENSE" >nul
copy /y README.md "dist\Mezclon\README.md" >nul
copy /y THIRD_PARTY.md "dist\Mezclon\THIRD_PARTY.md" >nul
powershell -NoProfile -Command "Compress-Archive -Path 'dist\Mezclon\*' -DestinationPath 'dist\Mezclon-win64.zip' -Force" || goto :error
powershell -NoProfile -Command "(Get-FileHash 'dist\Mezclon-win64.zip' -Algorithm SHA256).Hash.ToLower() + '  Mezclon-win64.zip' | Out-File -Encoding ascii 'dist\SHA256SUMS.txt'" || goto :error
powershell -NoProfile -Command "(Get-FileHash 'dist\Mezclon\Mezclon.exe' -Algorithm SHA256).Hash.ToLower() + '  Mezclon.exe' | Out-File -Encoding ascii -Append 'dist\SHA256SUMS.txt'" || goto :error

echo.
echo ============================================
echo   LISTO
echo   Programa: dist\Mezclon\Mezclon.exe
echo   Para compartirlo: dist\Mezclon-win64.zip  (y dist\SHA256SUMS.txt con su huella)
echo ============================================
start "" "dist\Mezclon"
pause
exit /b 0

:error
echo.
echo *** Algo fallo. Revisa el mensaje de arriba. ***
pause
exit /b 1
