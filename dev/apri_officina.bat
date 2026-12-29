@echo off
setlocal
cd /d "%~dp0\.."

set "PY_CMD="
if exist ".venv\Scripts\python.exe" set "PY_CMD=.venv\Scripts\python.exe"
if defined PY_CMD goto :RUN_GEN

python --version >nul 2>&1
if errorlevel 1 goto :TRY_PY
set "PY_CMD=python"
goto :RUN_GEN

:TRY_PY
py -3 --version >nul 2>&1
if errorlevel 1 goto :OPEN_HTML
set "PY_CMD=py -3"

:RUN_GEN
"%PY_CMD%" "dev\officina.py"

:OPEN_HTML
if not exist "dev\officina.html" goto :MISSING_HTML
start "" "dev\officina.html"
exit /b 0

:MISSING_HTML
echo File dev\officina.html non trovato. Verificare la presenza di Python.
pause
exit /b 1
