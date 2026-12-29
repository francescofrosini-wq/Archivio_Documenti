@echo off
setlocal
cd /d "%~dp0"
title Archivio Documenti Pro

set "PY_EXE=python"
if exist "%~dp0.venv\Scripts\python.exe" set "PY_EXE=%~dp0.venv\Scripts\python.exe"

echo [INFO] Avvio di Archivio Documenti Pro su http://127.0.0.1:8765 ...

set "ARCHIVIO_OPEN_BROWSER=1"
"%PY_EXE%" -m uvicorn backend.server:app --host 127.0.0.1 --port 8765
if errorlevel 1 goto :START_ERR
goto :EOF

:START_ERR
echo.
echo [ERRORE] Impossibile avviare il server locale.
echo Verifica che Python 3.10+ e le dipendenze in requirements.txt siano installate.
pause
endlocal
