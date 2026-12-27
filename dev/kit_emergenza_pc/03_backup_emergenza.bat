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

set "DETECTED_DBX="
call :REFRESH_DBX_PATH

:MENU
cls
echo ====================================================================
echo   03 - CASSAFORTE RIPETIBILITA 100%% - Regola 3-2-1 ^(POOL Unico^)
echo   Struttura a 7 cartelle: _ARCHIVIO_SVILUPPO_PROGETTO
echo ====================================================================
echo.
if defined DETECTED_DBX (
    echo   Cartella Dropbox attiva su questo PC: %DETECTED_DBX%
) else (
    echo   Cartella Dropbox attiva su questo PC: [NON ANCORA IMPOSTATA]
)
echo.
echo   Scegli cosa vuoi fare:
echo.
echo   [1] Congelamento COMPLETO su Chiavetta USB / Disco Esterno
echo       POOL unico senza duplicati + Bundle tutti i repo + .exe + Dati Sync
echo.
echo   [2] Congelamento COMPLETO su NAS di rete
echo       Stessa struttura a 7 cartelle su \\NAS\...
echo.
echo   [3] Congelamento COMPLETO su Dropbox Business
echo       Conferma cartella + POOL software/librerie senza duplicati
echo.
echo   [4] Aggiornamento RAPIDO SERALE su Dropbox Business - 3-5 sec
echo       Solo .bundle verificati CORRENTE + Kit Emergenza + Release .exe
echo.
echo   [5] Scegli / Memorizza cartella Dropbox Business di questo PC
echo       Funziona su qualsiasi drive - D:\, E:\, ecc. - ricordata sempre
echo.
echo   [0] Esci
echo.
set "SCELTA="
set /p "SCELTA=Digita 1, 2, 3, 4, 5 oppure 0 e premi INVIO: "

if "%SCELTA%"=="1" goto :BACKUP_USB
if "%SCELTA%"=="2" goto :BACKUP_NAS
if "%SCELTA%"=="3" goto :BACKUP_DROPBOX_FULL
if "%SCELTA%"=="4" goto :BACKUP_DROPBOX_SERALE
if "%SCELTA%"=="5" goto :CONFIG_DROPBOX_ONLY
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
call :CONFIRM_OR_PICK_DROPBOX
if not defined DETECTED_DBX goto :MENU
set "DEST_PATH=%DETECTED_DBX%"
set "IS_USB=0"
goto :RUN_FULL

:BACKUP_DROPBOX_SERALE
echo.
if not defined DETECTED_DBX call :CONFIRM_OR_PICK_DROPBOX
if not defined DETECTED_DBX goto :MENU
echo [INFO] Destinazione Dropbox su questo PC: %DETECTED_DBX%
"%PY_EXE%" "%SCRIPT_PY%" --serale --dest "%DETECTED_DBX%"
echo.
pause
goto :MENU

:CONFIG_DROPBOX_ONLY
echo.
call :CONFIRM_OR_PICK_DROPBOX
pause
goto :MENU

:RUN_FULL
call :ASK_SYNC_SOURCE
set "SW_FLAG="
set "SW_CHOICE=S"
set /p "SW_CHOICE=Aggiornare POOL software base - scarica SOLO i nuovi/cambiati? [S/N, INVIO=S]: "
if /I "%SW_CHOICE%"=="S" set "SW_FLAG=--with-installers"

set "WH_FLAG="
set "WH_CHOICE=S"
set /p "WH_CHOICE=Aggiornare POOL librerie Python .whl - senza duplicati? [S/N, INVIO=S]: "
if /I "%WH_CHOICE%"=="S" set "WH_FLAG=--with-wheels"

echo.
if defined DETECTED_SYNC (
    "%PY_EXE%" "%SCRIPT_PY%" --completo --dest "%DEST_PATH%" --sync-src "%DETECTED_SYNC%" %SW_FLAG% %WH_FLAG%
) else (
    "%PY_EXE%" "%SCRIPT_PY%" --completo --dest "%DEST_PATH%" %SW_FLAG% %WH_FLAG%
)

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

:REFRESH_DBX_PATH
set "DETECTED_DBX="
set "TMP_DBX=%TEMP%\archivio_dbx_path_%RANDOM%.txt"
"%PY_EXE%" "%SCRIPT_PY%" --mostra-dropbox > "%TMP_DBX%" 2>nul
if exist "%TMP_DBX%" (
    set /p DETECTED_DBX=<"%TMP_DBX%"
    del /q "%TMP_DBX%" >nul 2>&1
)
exit /b 0

:CONFIRM_OR_PICK_DROPBOX
if defined DETECTED_DBX (
    echo   Cartella Dropbox attiva su questo PC:
    echo   %DETECTED_DBX%
    echo.
    echo   - Premi INVIO per confermare questa cartella
    echo   - Digita S per scegliere un'altra cartella con la finestra Windows
    echo   - Oppure incolla direttamente un altro percorso
) else (
    echo   Nessuna cartella Dropbox rilevata automaticamente.
    echo   Digita S per aprire Sfoglia cartelle o incolla il percorso su D:\ / E:\ ...
)
echo.
set "DBX_IN="
set /p "DBX_IN=Scelta [INVIO / S / percorso]: "
if /I "%DBX_IN%"=="S" goto :PICK_DBX_DIALOG
if "%DBX_IN%"=="" exit /b 0
set "NEW_DBX=%DBX_IN%"
goto :SAVE_NEW_DBX

:PICK_DBX_DIALOG
set "NEW_DBX="
call :BROWSE_FOLDER NEW_DBX "Seleziona la cartella Dropbox Business su questo PC"
if "%NEW_DBX%"=="" exit /b 0

:SAVE_NEW_DBX
"%PY_EXE%" "%SCRIPT_PY%" --salva-dropbox "%NEW_DBX%"
if not errorlevel 1 set "DETECTED_DBX=%NEW_DBX%"
exit /b 0

:DETECT_SYNC_FOLDER
if not exist "%LOCALAPPDATA%\ArchivioDocumentiPro\archivio_documenti.db" exit /b 0
set "TMP_SYNC=%TEMP%\archivio_sync_path_%RANDOM%.txt"
"%PY_EXE%" -c "import sqlite3,sys;c=sqlite3.connect(sys.argv[1]);r=c.execute('SELECT valore FROM impostazioni WHERE chiave=?',('sync_folder',)).fetchone();print(r[0].strip() if r and r[0] else '')" "%LOCALAPPDATA%\ArchivioDocumentiPro\archivio_documenti.db" > "%TMP_SYNC%" 2>nul
if exist "%TMP_SYNC%" (
    set /p DETECTED_SYNC=<"%TMP_SYNC%"
    del /q "%TMP_SYNC%" >nul 2>&1
)
exit /b 0

:BROWSE_FOLDER
set "OUT_VAR=%~1"
set "DIALOG_TITLE=%~2"
set "PICKED_DIR="
set "TMP_PICK=%TEMP%\archivio_pick_%RANDOM%.txt"
powershell -NoProfile -STA -Command "Add-Type -AssemblyName System.Windows.Forms; $d = New-Object System.Windows.Forms.FolderBrowserDialog; $d.Description = '%DIALOG_TITLE%'; $d.ShowNewFolderButton = $true; if ($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.SelectedPath }" > "%TMP_PICK%" 2>nul
if exist "%TMP_PICK%" (
    set /p PICKED_DIR=<"%TMP_PICK%"
    del /q "%TMP_PICK%" >nul 2>&1
)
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
