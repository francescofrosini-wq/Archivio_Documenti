@echo off
setlocal EnableExtensions
title 03 - Backup di Emergenza (USB / NAS / Dropbox Kit)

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

REM Rileva automaticamente la cartella Sync salvata nel DB locale (se presente)
set "DETECTED_SYNC="
if exist "%REPO_DIR%\.venv\Scripts\python.exe" (
    for /f "usebackq delims=" %%s in (`"%REPO_DIR%\.venv\Scripts\python.exe" -c "import os, sqlite3, pathlib; p=pathlib.Path(os.environ.get('LOCALAPPDATA',''))/'ArchivioDocumentiPro'/'archivio_documenti.db'; c=sqlite3.connect(str(p)) if p.exists() else None; r=c.execute(\"SELECT valore FROM impostazioni WHERE chiave='sync_folder'\").fetchone() if c else None; print(r[0].strip() if r and r[0] else '')" 2^>nul`) do set "DETECTED_SYNC=%%s"
)

REM Data e ora leggibili per la cartella backup (AAAA-MM-GG_HHMM)
for /f "usebackq delims=" %%t in (`powershell -NoProfile -Command "Get-Date -Format 'yyyy-MM-dd_HHmm'"`) do set "STAMP=%%t"

:MENU
cls
echo ====================================================================
echo   03 - BACKUP DI EMERGENZA (Regola 3-2-1: Dropbox + USB + NAS)
echo ====================================================================
echo.
echo   Scegli cosa vuoi fare:
echo.
echo   [1] Backup OFFLINE su Chiavetta USB / Disco Esterno (CONSIGLIATO 1 volta al mese)
echo       Salva: Kit Emergenza + Dati Aziendali Sync + Codice Git completo (.bundle)
echo.
echo   [2] Backup su NAS di rete (es. \\NAS\Backup\Archivio_Documenti)
echo       Stesso backup completo datato, pensato per quando aggiornerai il NAS
echo.
echo   [3] Aggiorna la copia di "Kit_Emergenza_PC" dentro Dropbox Business
echo       Cosi' su un PC vergine hai sempre l'ultima versione pronta sul cloud
echo.
echo   [0] Esci
echo.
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
set /p "NAS_PATH=Inserisci il percorso di destinazione sul NAS: "
if "%NAS_PATH%"=="" (
    echo [ERRORE] Nessun percorso inserito.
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
echo.
if defined DETECTED_SYNC (
    echo [INFO] Cartella Sync rilevata automaticamente dall'app:
    echo        %DETECTED_SYNC%
    set /p "SYNC_CUSTOM=Premi INVIO per usare questa, oppure incolla un altro percorso: "
    if not "%SYNC_CUSTOM%"=="" set "DETECTED_SYNC=%SYNC_CUSTOM%"
) else (
    echo [INFO] Cartella Sync Dropbox non rilevata automaticamente.
    set /p "DETECTED_SYNC=Incolla il percorso della cartella Sync Dropbox (o premi INVIO per saltare i dati): "
)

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

REM 2. Copia dati aziendali Sync (DB + PDF/XML)
if defined DETECTED_SYNC (
    if exist "%DETECTED_SYNC%" (
        echo [2/3] Copia dati aziendali Sync da %DETECTED_SYNC% ...
        robocopy "%DETECTED_SYNC%" "%TARGET_BASE%\Dati_Sync_Aziendali" /E /R:2 /W:2 /NFL /NDL /NJH /NJS >nul
        if errorlevel 8 (
            echo [ERRORE] Errore durante la copia dei dati Sync!
        ) else (
            echo [OK] Dati aziendali Sync copiati.
        )
    ) else (
        echo [AVVISO] Cartella Sync non trovata: %DETECTED_SYNC% - passo saltato.
    )
) else (
    echo [2/3] Dati Sync saltati su richiesta.
)

REM 3. Crea archivio Git offline completo (.bundle)
if defined GIT_EXE (
    if exist "%REPO_DIR%\.git" (
        echo [3/3] Creazione archivio Git offline completo (codice + tutta la storia)...
        pushd "%REPO_DIR%"
        "%GIT_EXE%" bundle create "%TARGET_BASE%\Archivio_Documenti_codice_completo.bundle" --all
        if errorlevel 1 (
            echo [AVVISO] Creazione bundle Git non riuscita.
        ) else (
            echo [OK] Archivio codice offline salvato: Archivio_Documenti_codice_completo.bundle
        )
        popd
    ) else (
        echo [AVVISO] Repository %REPO_DIR% non trovato - bundle saltato.
    )
) else (
    echo [AVVISO] Git non trovato - bundle codice saltato.
)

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
echo   Percorso predefinito: %DEFAULT_DBX%
set /p "DBX_TARGET=Premi INVIO per usare questo, oppure incolla il percorso nella tua cartella Dropbox: "
if "%DBX_TARGET%"=="" set "DBX_TARGET=%DEFAULT_DBX%"

if not exist "%DBX_TARGET%" (
    mkdir "%DBX_TARGET%" 2>nul
    if errorlevel 1 (
        echo [ERRORE] Impossibile creare %DBX_TARGET%. Verifica dove si trova la tua cartella Dropbox.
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
