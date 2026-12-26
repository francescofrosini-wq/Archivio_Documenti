@echo off
setlocal EnableExtensions
title 02 - Ricostruisci Progetti in C:\Sviluppo

echo ====================================================================
echo   02 - RICOSTRUZIONE PROGETTI IN C:\Sviluppo
echo ====================================================================
echo.

REM 1. Verifica Git
set "GIT_EXE=git"
where git >nul 2>&1
if errorlevel 1 (
    if exist "C:\Program Files\Git\cmd\git.exe" (
        set "GIT_EXE=C:\Program Files\Git\cmd\git.exe"
        echo [INFO] Git trovato in C:\Program Files\Git\cmd\git.exe
    ) else (
        echo [ERRORE] Git non trovato! Lancia prima 01_installa_software.ps1
        echo          e riapri questa finestra.
        goto :END_ERR
    )
)
for /f "delims=" %%v in ('"%GIT_EXE%" --version') do echo [OK] %%v

REM 2. Verifica Python
where python >nul 2>&1
if errorlevel 1 (
    echo [ERRORE] Python non trovato nel PATH! Lancia prima 01_installa_software.ps1
    echo          e riapri questa finestra.
    goto :END_ERR
)
for /f "delims=" %%v in ('python --version') do echo [OK] %%v

REM 3. Crea cartella radice C:\Sviluppo (sempre fuori da Dropbox/OneDrive)
set "DEV_ROOT=C:\Sviluppo"
if not exist "%DEV_ROOT%" (
    echo.
    echo [INFO] Creazione cartella %DEV_ROOT% ...
    mkdir "%DEV_ROOT%"
    if errorlevel 1 (
        echo [ERRORE] Impossibile creare %DEV_ROOT%.
        goto :END_ERR
    )
)

REM ====================================================================
REM  ELENCO PROGETTI DA RICOSTRUIRE (aggiungi qui eventuali progetti futuri)
REM ====================================================================

call :CLONE_AND_SETUP "Archivio_Documenti" "https://github.com/francescofrosini-wq/Archivio_Documenti.git" "sviluppo-v0"
if errorlevel 1 goto :END_ERR

REM --- ESEMPIO PER FUTURI PROGETTI SEPARATI (copia la riga sopra) ---
REM call :CLONE_AND_SETUP "Nome_Nuovo_Progetto" "https://github.com/francescofrosini-wq/Nome_Nuovo_Progetto.git" "main"

echo.
echo ====================================================================
echo   [OK] TUTTI I PROGETTI IN C:\Sviluppo SONO PRONTI AL 100%%!
echo   Prossimi passi:
echo   1. Apri C:\Sviluppo\Archivio_Documenti in Google Antigravity.
echo   2. Avvia avvia.bat, inserisci API Key Gemini e cartella Sync Dropbox,
echo      poi premi "Importa da Sync".
echo ====================================================================
pause
exit /b 0

:CLONE_AND_SETUP
set "PROJ_NAME=%~1"
set "PROJ_URL=%~2"
set "PROJ_BRANCH=%~3"
set "PROJ_DIR=%DEV_ROOT%\%PROJ_NAME%"

echo.
echo --------------------------------------------------------------------
echo [PROGETTO] %PROJ_NAME% (branch: %PROJ_BRANCH%)
echo --------------------------------------------------------------------

if not exist "%PROJ_DIR%\.git" (
    echo [INFO] Clonazione da GitHub in %PROJ_DIR% ...
    "%GIT_EXE%" clone -b "%PROJ_BRANCH%" "%PROJ_URL%" "%PROJ_DIR%"
    if errorlevel 1 (
        echo [ERRORE] Clone di %PROJ_NAME% fallito. Controlla login GitHub e connessione.
        exit /b 1
    )
) else (
    echo [INFO] Cartella %PROJ_DIR% gia' presente: aggiorno riferimenti e tag...
)

pushd "%PROJ_DIR%"
"%GIT_EXE%" fetch --all --tags
if errorlevel 1 (
    echo [AVVISO] git fetch non riuscito per %PROJ_NAME%.
)

if exist "%PROJ_DIR%\dev\prepara_postazione.bat" (
    echo [INFO] Avvio dev\prepara_postazione.bat per %PROJ_NAME% ...
    call "%PROJ_DIR%\dev\prepara_postazione.bat" --nopause
    if errorlevel 1 (
        popd
        echo [ERRORE] Preparazione ambiente fallita per %PROJ_NAME%.
        exit /b 1
    )
) else (
    echo [INFO] Nessuno script dev\prepara_postazione.bat trovato in %PROJ_NAME%.
)
popd
exit /b 0

:END_ERR
echo.
echo ====================================================================
echo   [ERRORE] Ricostruzione interrotta. Leggi il messaggio sopra.
echo ====================================================================
pause
exit /b 1
