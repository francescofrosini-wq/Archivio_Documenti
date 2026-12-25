@echo off
setlocal
cd /d "%~dp0"
title Archivio Documenti Pro

set "PY_EXE=python"
if exist "%~dp0.venv\Scripts\python.exe" (
    set "PY_EXE=%~dp0.venv\Scripts\python.exe"
)

echo [INFO] Avvio di Archivio Documenti Pro su http://127.0.0.1:8765 ...

REM Apertura automatica browser non appena il server e' in ascolto
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "$url='http://127.0.0.1:8765/documenti'; $ok=$false; for($i=0;$i -lt 50;$i++){ try{ $c=New-Object System.Net.Sockets.TcpClient; $c.Connect('127.0.0.1',8765); $c.Close(); $ok=$true; break } catch { Start-Sleep -Milliseconds 300 } } if($ok){ Start-Process $url }"

"%PY_EXE%" -m uvicorn backend.server:app --host 127.0.0.1 --port 8765
if %errorlevel% neq 0 (
    echo.
    echo [ERRORE] Impossibile avviare il server locale.
    echo Verifica che Python 3.10+ e le dipendenze in requirements.txt siano installate.
    pause
)
endlocal
