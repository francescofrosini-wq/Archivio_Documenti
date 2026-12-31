@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
title [DEV - PROVA] Archivio Documenti Pro (Porta 8766)

REM Isola completamente i dati di prova dai dati aziendali reali!
set "ARCHIVIO_DATA_DIR=%LOCALAPPDATA%\ArchivioDocumentiPro_DEV"
set "ARCHIVIO_PORT=8766"

set "PY_EXE=python"
if exist "%CD%\.venv\Scripts\python.exe" (
    set "PY_EXE=%CD%\.venv\Scripts\python.exe"
)

echo ====================================================================
echo   MODALITA' PROVA (DEV) - Archivio Documenti Pro
echo   Indirizzo:     http://127.0.0.1:8766/documenti
echo   Cartella dati: %ARCHIVIO_DATA_DIR%
echo.
echo   I dati aziendali reali (porta 8765) NON vengono toccati!
echo ====================================================================
echo.

start "" /b powershell -NoProfile -WindowStyle Hidden -Command "$url='http://127.0.0.1:8766/documenti'; $ok=$false; for($i=0;$i -lt 50;$i++){ try{ $c=New-Object System.Net.Sockets.TcpClient; $c.Connect('127.0.0.1',8766); $c.Close(); $ok=$true; break } catch { Start-Sleep -Milliseconds 300 } } if($ok){ Start-Process $url }"

"%PY_EXE%" -m uvicorn backend.server:app --host 127.0.0.1 --port 8766
if %errorlevel% neq 0 (
    echo.
    echo [ERRORE] Impossibile avviare il server DEV.
    echo Esegui prima dev\prepara_postazione.bat per configurare .venv.
    pause
)
endlocal
