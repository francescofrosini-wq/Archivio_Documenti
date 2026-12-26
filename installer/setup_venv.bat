@echo off
setlocal
cd /d "%~dp0"
title Configurazione ambiente — Archivio Documenti Pro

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
%SYS_PY% -m venv "%~dp0.venv"
if errorlevel 1 goto :ERR_VENV

:INSTALL_DEPS
echo [INFO] Installazione / aggiornamento dipendenze applicative...
"%~dp0.venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>&1
"%~dp0.venv\Scripts\python.exe" -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 goto :ERR_PIP

echo.
echo [OK] Ambiente Python pronto!
exit /b 0

:ERR_PYTHON
echo.
echo [ERRORE] Python non trovato su questo PC.
echo Installa Python 3.12 o 3.14 da https://www.python.org/downloads/
echo ricordando di spuntare "Add python.exe to PATH", poi rilancia setup_venv.bat.
pause
exit /b 1

:ERR_VENV
echo.
echo [ERRORE] Creazione ambiente virtuale Python fallita.
pause
exit /b 1

:ERR_PIP
echo.
echo [ERRORE] Installazione dipendenze fallita. Controlla la connessione Internet.
pause
exit /b 1
