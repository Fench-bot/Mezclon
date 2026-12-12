@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0\.."
REM Requiere haber corrido build.bat (dist\Mezclon) e instalar Inno Setup 6: https://jrsoftware.org/isdl.php
if not exist "dist\Mezclon\Mezclon.exe" ( echo Primero corre build.bat & pause & exit /b 1 )
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" ( echo No encuentro Inno Setup 6. Instalalo con: winget install JRSoftware.InnoSetup & pause & exit /b 1 )
for /f %%v in ('.venv\Scripts\python.exe -c "from mezclon.version import __version__ as v; print(v)"') do set "VER=%%v"
"%ISCC%" /DAppVersion=%VER% installer\mezclon.iss || ( pause & exit /b 1 )
powershell -NoProfile -Command "(Get-FileHash 'dist\Mezclon-Setup.exe' -Algorithm SHA256).Hash.ToLower() + '  Mezclon-Setup.exe' | Out-File -Encoding ascii -Append 'dist\SHA256SUMS.txt'"
echo.
echo LISTO: dist\Mezclon-Setup.exe
pause
