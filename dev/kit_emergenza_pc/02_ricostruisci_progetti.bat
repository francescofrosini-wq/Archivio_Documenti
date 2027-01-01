@echo off
setlocal EnableExtensions
title 02 - Ricostruisci Progetti in C:\Sviluppo (Online GitHub o Offline .bundle)

set "KIT_DIR=%~dp0"
if "%KIT_DIR:~-1%"=="\" set "KIT_DIR=%KIT_DIR:~0,-1%"
for %%I in ("%KIT_DIR%\..") do set "VAULT_PARENT=%%~fI"

echo ====================================================================
echo   02 - RICOSTRUZIONE PROGETTI IN C:\Sviluppo
echo   Supporta sia GitHub online sia Ripristino 100%% OFFLINE da .bundle
echo ====================================================================
echo.

REM 1. Verifica Git
set "GIT_EXE=git"
where git >nul 2>&1
if errorlevel 1 call :FIND_GIT_FALLBACK
if "%GIT_EXE%"=="" goto :END_ERR
for /f "delims=" %%v in ('"%GIT_EXE%" --version') do echo [OK] %%v

REM 2. Verifica Python
where python >nul 2>&1
if errorlevel 1 (
    echo [ERRORE] Python non trovato nel PATH! Lancia prima 01_installa_software.ps1 e riapri.
    goto :END_ERR
)
for /f "delims=" %%v in ('python --version') do echo [OK] %%v

REM 3. Rileva eventuale Cassaforte offline accanto al Kit (bundle + wheelhouse)
set "BUNDLE_DIR="
if exist "%VAULT_PARENT%\03_CODICE_SORGENTE_BUNDLE\CORRENTE" set "BUNDLE_DIR=%VAULT_PARENT%\03_CODICE_SORGENTE_BUNDLE\CORRENTE"

set "WHEELHOUSE_DIR="
if exist "%VAULT_PARENT%\02_LIBRERIE_PYTHON_WHEELHOUSE" call :DETECT_LATEST_WHEELHOUSE

echo.
echo   Scegli la modalita' di ripristino:
echo   [1] Online da GitHub - con piano B automatico da .bundle se GitHub non risponde
echo   [2] 100%% OFFLINE da Cassaforte - usa file .bundle e Wheelhouse .whl senza Internet
echo.
set "MODE_CHOICE=1"
set /p "MODE_CHOICE=Scelta [1 o 2, INVIO=1]: "
if "%MODE_CHOICE%"=="2" call :ASK_OFFLINE_PATHS

REM 4. Crea cartella radice C:\Sviluppo (sempre fuori da Dropbox/OneDrive)
set "DEV_ROOT=C:\Sviluppo"
if not exist "%DEV_ROOT%" mkdir "%DEV_ROOT%"
if errorlevel 1 goto :END_ERR

REM ====================================================================
REM  ELENCO PROGETTI DA RICOSTRUIRE (Prodotto + BackOffice + Rapportini)
REM ====================================================================
call :CLONE_AND_SETUP "Archivio_Documenti" "https://github.com/francescofrosini-wq/Archivio_Documenti.git" "main"
if errorlevel 1 goto :END_ERR

call :CLONE_AND_SETUP "Archivio_BackOffice" "https://github.com/francescofrosini-wq/Archivio_BackOffice.git" "main"

call :CLONE_AND_SETUP "Rapportini" "https://github.com/francescofrosini-wq/Rapportini.git" "main"

echo.
echo ====================================================================
echo   [OK] RICOSTRUZIONE PROGETTI IN C:\Sviluppo COMPLETATA!
echo   Prossimi passi:
echo   1. Apri C:\Sviluppo\Archivio_Documenti in Google Antigravity o VS Code.
echo   2. Avvia avvia.bat, inserisci API Key Gemini e cartella Sync Dropbox,
echo      poi premi "Importa da Sync".
echo   3. Apri il Cruscotto Unificato da C:\Sviluppo\Archivio_BackOffice\apri_cruscotto.bat
echo ====================================================================
pause
exit /b 0

:FIND_GIT_FALLBACK
if exist "C:\Program Files\Git\cmd\git.exe" (
    set "GIT_EXE=C:\Program Files\Git\cmd\git.exe"
) else (
    echo [ERRORE] Git non trovato! Lancia prima 01_installa_software.ps1 e riapri.
    set "GIT_EXE="
)
exit /b 0

:DETECT_LATEST_WHEELHOUSE
for /f "delims=" %%d in ('dir /b /ad /o-n "%VAULT_PARENT%\02_LIBRERIE_PYTHON_WHEELHOUSE" 2^>nul') do (
    if not defined WHEELHOUSE_DIR set "WHEELHOUSE_DIR=%VAULT_PARENT%\02_LIBRERIE_PYTHON_WHEELHOUSE\%%d"
)
exit /b 0

:ASK_OFFLINE_PATHS
echo.
if defined BUNDLE_DIR echo [INFO] Cartella .bundle rilevata: %BUNDLE_DIR%
set "IN_BD="
set /p "IN_BD=Percorso cartella .bundle [INVIO per confermare quella rilevata]: "
if not "%IN_BD%"=="" set "BUNDLE_DIR=%IN_BD%"

if defined WHEELHOUSE_DIR echo [INFO] Wheelhouse .whl rilevata: %WHEELHOUSE_DIR%
set "IN_WH="
set /p "IN_WH=Percorso Wheelhouse .whl [INVIO per confermare, o vuoto se online]: "
if not "%IN_WH%"=="" set "WHEELHOUSE_DIR=%IN_WH%"
exit /b 0

:CLONE_AND_SETUP
set "PROJ_NAME=%~1"
set "PROJ_URL=%~2"
set "PROJ_BRANCH=%~3"
set "PROJ_DIR=%DEV_ROOT%\%PROJ_NAME%"
set "BUNDLE_FILE=%BUNDLE_DIR%\%PROJ_NAME%_latest.bundle"

echo.
echo --------------------------------------------------------------------
echo [PROGETTO] %PROJ_NAME% - branch: %PROJ_BRANCH%
echo --------------------------------------------------------------------

if exist "%PROJ_DIR%\.git" goto :PROJECT_EXISTS

if "%MODE_CHOICE%"=="2" goto :CLONE_FROM_BUNDLE

echo [INFO] Clonazione online da GitHub in %PROJ_DIR% ...
"%GIT_EXE%" clone -b "%PROJ_BRANCH%" "%PROJ_URL%" "%PROJ_DIR%"
if not errorlevel 1 goto :AFTER_CLONE

echo [AVVISO] Clone online non riuscito per %PROJ_NAME%. Provo piano B OFFLINE da .bundle ...

:CLONE_FROM_BUNDLE
if not defined BUNDLE_DIR goto :BUNDLE_MISSING
if not exist "%BUNDLE_FILE%" goto :BUNDLE_MISSING
echo [INFO] Ripristino OFFLINE dal bundle verificato: %BUNDLE_FILE% ...
"%GIT_EXE%" clone -b "%PROJ_BRANCH%" "%BUNDLE_FILE%" "%PROJ_DIR%"
if errorlevel 1 (
    echo [ERRORE] Ripristino dal bundle fallito per %PROJ_NAME%.
    exit /b 1
)
"%GIT_EXE%" -C "%PROJ_DIR%" remote set-url origin "%PROJ_URL%"
goto :AFTER_CLONE

:BUNDLE_MISSING
echo [AVVISO] Nessun bundle offline trovato per %PROJ_NAME% - salto se progetto opzionale.
if /I "%PROJ_NAME%"=="Archivio_Documenti" exit /b 1
exit /b 0

:PROJECT_EXISTS
echo [INFO] Cartella %PROJ_DIR% gia' presente: mantengo repository locale.
if not "%MODE_CHOICE%"=="2" "%GIT_EXE%" -C "%PROJ_DIR%" fetch --all --tags

:AFTER_CLONE
if not exist "%PROJ_DIR%\dev\prepara_postazione.bat" exit /b 0
pushd "%PROJ_DIR%"
if "%MODE_CHOICE%"=="2" goto :SETUP_OFFLINE
echo [INFO] Avvio dev\prepara_postazione.bat per %PROJ_NAME% ...
call "%PROJ_DIR%\dev\prepara_postazione.bat" --nopause
set "SETUP_RC=%ERRORLEVEL%"
popd
exit /b %SETUP_RC%

:SETUP_OFFLINE
if defined WHEELHOUSE_DIR (
    echo [INFO] Avvio dev\prepara_postazione.bat --offline %WHEELHOUSE_DIR% ...
    call "%PROJ_DIR%\dev\prepara_postazione.bat" --nopause --offline "%WHEELHOUSE_DIR%"
) else (
    call "%PROJ_DIR%\dev\prepara_postazione.bat" --nopause
)
set "SETUP_RC=%ERRORLEVEL%"
popd
exit /b %SETUP_RC%

:END_ERR
echo.
echo ====================================================================
echo   [ERRORE] Ricostruzione interrotta. Leggi il messaggio sopra.
echo ====================================================================
pause
exit /b 1
