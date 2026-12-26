@echo off
setlocal EnableExtensions
title 03 - Backup di Emergenza (USB / NAS / Dropbox Business)

set "KIT_DIR=%~dp0"
if "%KIT_DIR:~-1%"=="\" set "KIT_DIR=%KIT_DIR:~0,-1%"
set "REPO_DIR=C:\Sviluppo\Archivio_Documenti"

REM Rileva Git
set "GIT_EXE=git"
where git >nul 2>&1
if errorlevel 1 (
    if exist "C:\Program Files\Git\cmd\git.exe" (
        set "GIT_EXE=C:\Program Files\Git\cmd\git.exe"
    ) else (
        set "GIT_EXE="
    )
)

REM Rileva percorsi in subroutine pulite fuori dai blocchi IF
set "DETECTED_SYNC="
call :DETECT_SYNC_FOLDER

set "DETECTED_DBX="
call :DETECT_DROPBOX_ROOT

REM Data e ora leggibili per la cartella backup
for /f "usebackq delims=" %%t in (`powershell -NoProfile -Command "Get-Date -Format 'yyyy-MM-dd_HHmm'"`) do set "STAMP=%%t"

:MENU
cls
echo ====================================================================
echo   03 - BACKUP DI EMERGENZA - Regola 3-2-1: Dropbox + USB + NAS
echo ====================================================================
echo.
echo   Scegli cosa vuoi fare:
echo.
echo   [1] Backup OFFLINE su Chiavetta USB / Disco Esterno ^(1 volta al mese^)
echo       Salva: Kit Emergenza + Dati Aziendali Sync + Codice Git ^(.bundle^)
echo.
echo   [2] Backup su NAS di rete ^(es. \\NAS\Backup\Archivio_Documenti^)
echo       Stesso backup completo datato, pronto per quando aggiornerai il NAS
echo.
echo   [3] Aggiorna la copia di "Kit_Emergenza_PC" dentro Dropbox Business
echo       Rileva automaticamente Dropbox Business o apre "Sfoglia cartelle"
echo.
echo   [0] Esci
echo.
set "SCELTA="
set /p "SCELTA=Digita 1, 2, 3 oppure 0 e premi INVIO: "

if "%SCELTA%"=="1" goto :BACKUP_USB
if "%SCELTA%"=="2" goto :BACKUP_NAS
if "%SCELTA%"=="3" goto :SYNC_KIT_DROPBOX
if "%SCELTA%"=="0" exit /b 0
goto :MENU

:BACKUP_USB
echo.
echo --------------------------------------------------------------------
echo   BACKUP OFFLINE SU CHIAVETTA USB / DISCO ESTERNO
echo --------------------------------------------------------------------
echo   Inserisci ora la chiavetta USB di emergenza nel PC.
echo.
set "USB_DRIVE="
set /p "USB_DRIVE=Inserisci la lettera dell'unita' USB (es. E oppure F): "
set "USB_DRIVE=%USB_DRIVE::=%"
set "USB_DRIVE=%USB_DRIVE:\=%"
if "%USB_DRIVE%"=="" (
    echo [ERRORE] Nessuna lettera inserita.
    pause
    goto :MENU
)
if not exist "%USB_DRIVE%:\" (
    echo [ERRORE] Unita' %USB_DRIVE%:\ non trovata! Controlla che la chiavetta sia collegata.
    pause
    goto :MENU
)
set "TARGET_BASE=%USB_DRIVE%:\Backup_Emergenza_Archivio\Backup_%STAMP%"
set "IS_USB=1"
goto :DO_FULL_BACKUP

:BACKUP_NAS
echo.
echo --------------------------------------------------------------------
echo   BACKUP SU NAS DI RETE
echo --------------------------------------------------------------------
echo   Esempio percorso: \\NAS\Backup\Archivio_Documenti  oppure  Z:\Backup_Archivio
echo.
set "NAS_PATH="
set /p "NAS_PATH=Incolla percorso NAS oppure digita S per aprire Sfoglia cartelle: "
if /I "%NAS_PATH%"=="S" call :BROWSE_FOLDER NAS_PATH "Seleziona la cartella di backup sul NAS"
if "%NAS_PATH%"=="" (
    echo [ERRORE] Nessun percorso selezionato.
    pause
    goto :MENU
)
if not exist "%NAS_PATH%" (
    echo [INFO] Provo a creare la cartella %NAS_PATH% ...
    mkdir "%NAS_PATH%" 2>nul
    if errorlevel 1 (
        echo [ERRORE] Percorso NAS non raggiungibile: %NAS_PATH%
        echo          Verifica che il NAS sia acceso e raggiungibile dalla rete.
        pause
        goto :MENU
    )
)
set "TARGET_BASE=%NAS_PATH%\Backup_%STAMP%"
set "IS_USB=0"
goto :DO_FULL_BACKUP

:DO_FULL_BACKUP
call :ASK_SYNC_SOURCE
echo.
echo [INFO] Creazione cartella backup: %TARGET_BASE%
mkdir "%TARGET_BASE%"
if errorlevel 1 (
    echo [ERRORE] Impossibile creare la cartella di destinazione.
    pause
    goto :MENU
)

REM 1. Copia Kit Emergenza PC aggiornato
echo [1/3] Copia di Kit_Emergenza_PC aggiornato...
robocopy "%KIT_DIR%" "%TARGET_BASE%\Kit_Emergenza_PC" /E /R:2 /W:2 /NFL /NDL /NJH /NJS >nul
if errorlevel 8 (
    echo [ERRORE] Errore durante la copia di Kit_Emergenza_PC.
) else (
    echo [OK] Kit_Emergenza_PC copiato.
)

REM 2. Copia dati aziendali Sync
call :COPY_SYNC_DATA

REM 3. Crea archivio Git offline completo (.bundle)
call :RUN_GIT_BUNDLE

echo.
echo ====================================================================
echo   [OK] BACKUP COMPLETATO IN:
echo        %TARGET_BASE%
if "%IS_USB%"=="1" (
    echo.
    echo   *** PROMEMORIA SICUREZZA ***
    echo   1. Fai "Rimozione sicura" e SCOLLEGA SUBITO la chiavetta USB!
    echo   2. Riponila in un cassetto/cassaforte scollegata dal PC:
    echo      cosi' e' immune al 100%% da virus e ransomware.
    echo   3. Ripeti questo backup 1 volta al mese o dopo grandi lotti.
)
echo ====================================================================
pause
goto :MENU

:SYNC_KIT_DROPBOX
echo.
echo --------------------------------------------------------------------
echo   AGGIORNA COPIA DEL KIT EMERGENZA SU DROPBOX BUSINESS
echo --------------------------------------------------------------------
set "DEFAULT_DBX=%USERPROFILE%\Dropbox\Kit_Emergenza_PC"
if defined DETECTED_DBX set "DEFAULT_DBX=%DETECTED_DBX%\Kit_Emergenza_PC"
echo   Cartella Dropbox rilevata automaticamente:
echo   %DEFAULT_DBX%
echo.
echo   - Premi INVIO per usare questo percorso
echo   - Digita S e premi INVIO per scegliere la cartella con la finestra Windows
echo   - Oppure incolla direttamente un altro percorso completo
echo.
set "DBX_CHOICE="
set /p "DBX_CHOICE=Scelta [INVIO / S / percorso]: "
set "DBX_TARGET=%DEFAULT_DBX%"
if /I "%DBX_CHOICE%"=="S" goto :SYNC_KIT_BROWSE
if not "%DBX_CHOICE%"=="" set "DBX_TARGET=%DBX_CHOICE%"
goto :SYNC_KIT_COPY

:SYNC_KIT_BROWSE
set "BROWSED="
call :BROWSE_FOLDER BROWSED "Seleziona la cartella Dropbox dove salvare Kit_Emergenza_PC"
if not "%BROWSED%"=="" set "DBX_TARGET=%BROWSED%\Kit_Emergenza_PC"

:SYNC_KIT_COPY

if not exist "%DBX_TARGET%" (
    mkdir "%DBX_TARGET%" 2>nul
    if errorlevel 1 (
        echo [ERRORE] Impossibile creare %DBX_TARGET%. Verifica il percorso scelto.
        pause
        goto :MENU
    )
)

robocopy "%KIT_DIR%" "%DBX_TARGET%" /MIR /R:2 /W:2 /NFL /NDL /NJH /NJS >nul
if errorlevel 8 (
    echo [ERRORE] Errore durante l'aggiornamento su Dropbox.
) else (
    echo.
    echo [OK] Kit_Emergenza_PC aggiornato in: %DBX_TARGET%
    echo      Attendi qualche secondo che Dropbox termini la sincronizzazione cloud.
)
pause
goto :MENU

REM ====================================================================
REM  SUBROUTINE PULITE (fuori dai blocchi IF per evitare errori cmd.exe)
REM ====================================================================

:DETECT_SYNC_FOLDER
if not exist "%REPO_DIR%\.venv\Scripts\python.exe" exit /b 0
if not exist "%LOCALAPPDATA%\ArchivioDocumentiPro\archivio_documenti.db" exit /b 0
for /f "usebackq delims=" %%s in (`"%REPO_DIR%\.venv\Scripts\python.exe" -c "import sqlite3,sys;c=sqlite3.connect(sys.argv[1]);r=c.execute('SELECT valore FROM impostazioni WHERE chiave=?',('sync_folder',)).fetchone();print(r[0].strip() if r and r[0] else '')" "%LOCALAPPDATA%\ArchivioDocumentiPro\archivio_documenti.db" 2^>nul`) do set "DETECTED_SYNC=%%s"
exit /b 0

:DETECT_DROPBOX_ROOT
for /f "usebackq delims=" %%d in (`powershell -NoProfile -Command "$candidates = @((Join-Path $env:LOCALAPPDATA 'Dropbox\info.json'), (Join-Path $env:APPDATA 'Dropbox\info.json')); foreach ($f in $candidates) { if (Test-Path $f) { try { $j = Get-Content -Raw -Encoding UTF8 $f | ConvertFrom-Json; if ($j.business -and $j.business.path) { Write-Output $j.business.path; break }; if ($j.personal -and $j.personal.path) { Write-Output $j.personal.path; break } } catch {} } }" 2^>nul`) do set "DETECTED_DBX=%%d"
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
echo [INFO] Cartella Sync Dropbox non rilevata automaticamente.
set "SYNC_CHOICE="
set /p "SYNC_CHOICE=Incolla percorso Sync, digita S per Sfoglia cartelle, o INVIO per saltare: "
if /I "%SYNC_CHOICE%"=="S" call :BROWSE_FOLDER DETECTED_SYNC "Seleziona la cartella Sync di Archivio Documenti"
if /I not "%SYNC_CHOICE%"=="S" set "DETECTED_SYNC=%SYNC_CHOICE%"
exit /b 0

:ASK_SYNC_HAS_DEFAULT
echo [INFO] Cartella Sync rilevata automaticamente dall'app:
echo        %DETECTED_SYNC%
set "SYNC_CUSTOM="
set /p "SYNC_CUSTOM=Premi INVIO per usarla, digita S per Sfoglia, o incolla un altro percorso: "
if /I "%SYNC_CUSTOM%"=="S" goto :ASK_SYNC_BROWSE
if not "%SYNC_CUSTOM%"=="" set "DETECTED_SYNC=%SYNC_CUSTOM%"
exit /b 0

:ASK_SYNC_BROWSE
set "PICKED_SYNC="
call :BROWSE_FOLDER PICKED_SYNC "Seleziona la cartella Sync di Archivio Documenti"
if not "%PICKED_SYNC%"=="" set "DETECTED_SYNC=%PICKED_SYNC%"
exit /b 0

:COPY_SYNC_DATA
if not defined DETECTED_SYNC (
    echo [2/3] Dati Sync saltati su richiesta.
    exit /b 0
)
if not exist "%DETECTED_SYNC%" (
    echo [AVVISO] Cartella Sync non trovata: %DETECTED_SYNC% - passo saltato.
    exit /b 0
)
echo [2/3] Copia dati aziendali Sync da %DETECTED_SYNC% ...
robocopy "%DETECTED_SYNC%" "%TARGET_BASE%\Dati_Sync_Aziendali" /E /R:2 /W:2 /NFL /NDL /NJH /NJS >nul
if errorlevel 8 (
    echo [ERRORE] Errore durante la copia dei dati Sync!
) else (
    echo [OK] Dati aziendali Sync copiati.
)
exit /b 0

:RUN_GIT_BUNDLE
if not defined GIT_EXE (
    echo [AVVISO] Git non trovato - bundle codice saltato.
    exit /b 0
)
if not exist "%REPO_DIR%\.git" (
    echo [AVVISO] Repository %REPO_DIR% non trovato - bundle saltato.
    exit /b 0
)
echo [3/3] Creazione archivio Git offline completo - codice e storia...
pushd "%REPO_DIR%"
"%GIT_EXE%" bundle create "%TARGET_BASE%\Archivio_Documenti_codice_completo.bundle" --all
if errorlevel 1 (
    echo [AVVISO] Creazione bundle Git non riuscita.
) else (
    echo [OK] Archivio codice offline salvato: Archivio_Documenti_codice_completo.bundle
)
popd
exit /b 0
