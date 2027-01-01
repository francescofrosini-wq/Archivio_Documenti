@echo off
setlocal
cd /d "%~dp0"
title Configurazione ambiente — Archivio Documenti Pro

set "SILENT_MODE=0"
if /i "%~1"=="/SILENT" set "SILENT_MODE=1"

echo ====================================================================
echo   Archivio Documenti Pro - Configurazione Ambiente Python
echo ====================================================================
echo.

set "SYS_PY="
python --version >nul 2>&1
if not errorlevel 1 set "SYS_PY=python"
if defined SYS_PY goto :FOUND_PY

py -3 --version >nul 2>&1
if not errorlevel 1 set "SYS_PY=py -3"
if defined SYS_PY goto :FOUND_PY

if exist "C:\Python314\python.exe" set "SYS_PY=C:\Python314\python.exe"
if defined SYS_PY goto :FOUND_PY

goto :ERR_PYTHON

:FOUND_PY
echo [INFO] Python rilevato: %SYS_PY%

if exist "%~dp0.venv\Scripts\python.exe" goto :INSTALL_DEPS
echo [INFO] Creazione ambiente Python dedicato...
if "%SYS_PY%"=="py -3" goto :VENV_PYLAUNCHER
"%SYS_PY%" -m venv "%~dp0.venv"
if errorlevel 1 goto :ERR_VENV
goto :INSTALL_DEPS

:VENV_PYLAUNCHER
py -3 -m venv "%~dp0.venv"
if errorlevel 1 goto :ERR_VENV

:INSTALL_DEPS
echo [INFO] Installazione / aggiornamento dipendenze applicative...
"%~dp0.venv\Scripts\python.exe" -m pip install --require-hashes --no-deps -r "%~dp0requirements.lock.txt"
if errorlevel 1 goto :ERR_PIP

echo.
echo [OK] Ambiente Python pronto!
exit /b 0

:ERR_PYTHON
echo.
echo [ERRORE] Python non trovato su questo PC.
echo Installa Python 3.12 o 3.14 da https://www.python.org/downloads/
echo ricordando di spuntare "Add python.exe to PATH", poi rilancia setup_venv.bat.
if "%SILENT_MODE%"=="0" pause
exit /b 1

:ERR_VENV
echo.
echo [ERRORE] Creazione ambiente virtuale Python fallita.
if "%SILENT_MODE%"=="0" pause
exit /b 2

:ERR_PIP
echo.
echo [ERRORE] Installazione dipendenze fallita. Controlla la connessione Internet.
if "%SILENT_MODE%"=="0" pause
exit /b 3
