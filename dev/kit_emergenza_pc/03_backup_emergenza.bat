@echo off
setlocal EnableExtensions
title 03 - Cassaforte Ripetibilita 100% (Dropbox Business + USB + NAS)

set "REPO_DIR=C:\Sviluppo\Archivio_Documenti"
set "VENV_PY=%REPO_DIR%\.venv\Scripts\python.exe"
set "PY_EXE=python"
if exist "%VENV_PY%" set "PY_EXE=%VENV_PY%"
set "SCRIPT_PY=%REPO_DIR%\dev\backup_cassaforte.py"

if not exist "%SCRIPT_PY%" (
    echo [ERRORE] Script non trovato: %SCRIPT_PY%
    pause
    exit /b 1
)

set "DETECTED_SYNC="
call :DETECT_SYNC_FOLDER

:MENU
cls
echo ====================================================================
echo   03 - CASSAFORTE RIPETIBILITA 100%% - Regola 3-2-1
echo   Struttura a 7 cartelle: _ARCHIVIO_SVILUPPO_PROGETTO
echo ====================================================================
echo.
echo   Scegli cosa vuoi fare:
echo.
echo   [1] Congelamento COMPLETO su Chiavetta USB / Disco Esterno
echo       Salva: Kit + Bundle verificati tutti i repo + .exe + Dati Sync + Collaudo
echo       Opzionale: pacchetti .whl Wheelhouse offline
echo.
echo   [2] Congelamento COMPLETO su NAS di rete
echo       Stessa struttura a 7 cartelle su \\NAS\...
echo.
echo   [3] Congelamento COMPLETO su Dropbox Business
echo       Aggiorna _ARCHIVIO_SVILUPPO_PROGETTO dentro Dropbox Business
echo.
echo   [4] Aggiornamento RAPIDO SERALE su Dropbox Business - 3-5 sec
echo       Solo .bundle verificati CORRENTE + Kit Emergenza + Release .exe
echo.
echo   [0] Esci
echo.
set "SCELTA="
set /p "SCELTA=Digita 1, 2, 3, 4 oppure 0 e premi INVIO: "

if "%SCELTA%"=="1" goto :BACKUP_USB
if "%SCELTA%"=="2" goto :BACKUP_NAS
if "%SCELTA%"=="3" goto :BACKUP_DROPBOX_FULL
if "%SCELTA%"=="4" goto :BACKUP_DROPBOX_SERALE
if "%SCELTA%"=="0" exit /b 0
goto :MENU

:BACKUP_USB
echo.
set "USB_DRIVE="
set /p "USB_DRIVE=Inserisci la lettera dell'unita' USB/SSD (es. E oppure F): "
set "USB_DRIVE=%USB_DRIVE::=%"
set "USB_DRIVE=%USB_DRIVE:\=%"
if "%USB_DRIVE%"=="" goto :MENU
if not exist "%USB_DRIVE%:\" (
    echo [ERRORE] Unita' %USB_DRIVE%:\ non trovata!
    pause
    goto :MENU
)
set "DEST_PATH=%USB_DRIVE%:\"
set "IS_USB=1"
goto :RUN_FULL

:BACKUP_NAS
echo.
set "NAS_PATH="
set /p "NAS_PATH=Incolla percorso NAS oppure digita S per Sfoglia cartelle: "
if /I "%NAS_PATH%"=="S" call :BROWSE_FOLDER NAS_PATH "Seleziona cartella backup sul NAS"
if "%NAS_PATH%"=="" goto :MENU
set "DEST_PATH=%NAS_PATH%"
set "IS_USB=0"
goto :RUN_FULL

:BACKUP_DROPBOX_FULL
echo.
set "DEST_PATH="
set "IS_USB=0"
goto :RUN_FULL

:BACKUP_DROPBOX_SERALE
echo.
"%PY_EXE%" "%SCRIPT_PY%" --serale
echo.
pause
goto :MENU

:RUN_FULL
call :ASK_SYNC_SOURCE
set "WH_FLAG="
set "WH_CHOICE=S"
set /p "WH_CHOICE=Scaricare/aggiornare anche i pacchetti .whl Wheelhouse offline? [S/N, INVIO=S]: "
if /I "%WH_CHOICE%"=="S" set "WH_FLAG=--with-wheels"

echo.
if defined DEST_PATH goto :RUN_WITH_DEST
if defined DETECTED_SYNC (
    "%PY_EXE%" "%SCRIPT_PY%" --completo --sync-src "%DETECTED_SYNC%" %WH_FLAG%
) else (
    "%PY_EXE%" "%SCRIPT_PY%" --completo %WH_FLAG%
)
goto :AFTER_FULL

:RUN_WITH_DEST
if defined DETECTED_SYNC (
    "%PY_EXE%" "%SCRIPT_PY%" --completo --dest "%DEST_PATH%" --sync-src "%DETECTED_SYNC%" %WH_FLAG%
) else (
    "%PY_EXE%" "%SCRIPT_PY%" --completo --dest "%DEST_PATH%" %WH_FLAG%
)

:AFTER_FULL
if "%IS_USB%"=="1" call :SHOW_USB_REMINDER
pause
goto :MENU

:SHOW_USB_REMINDER
echo.
echo   *** PROMEMORIA SICUREZZA ***
echo   1. Fai Rimozione sicura e SCOLLEGA SUBITO la chiavetta USB / SSD!
echo   2. Riponila scollegata dal PC - immune al 100%% da virus e ransomware.
echo.
exit /b 0

:DETECT_SYNC_FOLDER
if not exist "%LOCALAPPDATA%\ArchivioDocumentiPro\archivio_documenti.db" exit /b 0
for /f "usebackq delims=" %%s in (`"%PY_EXE%" -c "import sqlite3,sys;c=sqlite3.connect(sys.argv[1]);r=c.execute('SELECT valore FROM impostazioni WHERE chiave=?',('sync_folder',)).fetchone();print(r[0].strip() if r and r[0] else '')" "%LOCALAPPDATA%\ArchivioDocumentiPro\archivio_documenti.db" 2^>nul`) do set "DETECTED_SYNC=%%s"
exit /b 0

:BROWSE_FOLDER
set "OUT_VAR=%~1"
set "DIALOG_TITLE=%~2"
set "PICKED_DIR="
for /f "usebackq delims=" %%p in (`powershell -NoProfile -STA -Command "Add-Type -AssemblyName System.Windows.Forms; $d = New-Object System.Windows.Forms.FolderBrowserDialog; $d.Description = '%DIALOG_TITLE%'; $d.ShowNewFolderButton = $true; if ($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.SelectedPath }" 2^>nul`) do set "PICKED_DIR=%%p"
set "%OUT_VAR%=%PICKED_DIR%"
exit /b 0

:ASK_SYNC_SOURCE
echo.
if defined DETECTED_SYNC goto :ASK_SYNC_HAS_DEFAULT
set "SYNC_CHOICE="
set /p "SYNC_CHOICE=Cartella Sync aziendale - incolla percorso, S per Sfoglia, o INVIO per saltare: "
if /I "%SYNC_CHOICE%"=="S" call :BROWSE_FOLDER DETECTED_SYNC "Seleziona cartella Sync"
if /I not "%SYNC_CHOICE%"=="S" set "DETECTED_SYNC=%SYNC_CHOICE%"
exit /b 0

:ASK_SYNC_HAS_DEFAULT
echo [INFO] Cartella Sync rilevata automaticamente: %DETECTED_SYNC%
set "SYNC_CUSTOM="
set /p "SYNC_CUSTOM=Premi INVIO per usarla, S per Sfoglia, o incolla altro percorso: "
if /I "%SYNC_CUSTOM%"=="S" call :BROWSE_FOLDER DETECTED_SYNC "Seleziona cartella Sync"
if /I not "%SYNC_CUSTOM%"=="S" if not "%SYNC_CUSTOM%"=="" set "DETECTED_SYNC=%SYNC_CUSTOM%"
exit /b 0
