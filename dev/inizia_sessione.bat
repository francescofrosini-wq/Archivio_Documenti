@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
title Inizia Sessione - Archivio Documenti Pro

echo ====================================================================
echo   INIZIA SESSIONE ^(ALLINEAMENTO CASA ^<--^> UFFICIO^)
echo   Cartella attiva: "%CD%"
echo ====================================================================
echo.

set "GIT_EXE=git"
where git >nul 2>&1
if errorlevel 1 call :FIND_GIT_FALLBACK
if "%GIT_EXE%"=="" goto :END_ERR

set "CUR_BRANCH="
for /f "delims=" %%b in ('"%GIT_EXE%" branch --show-current 2^>nul') do set "CUR_BRANCH=%%b"
if "%CUR_BRANCH%"=="" (
    echo [ERRORE] Impossibile determinare il branch attivo ^(detached HEAD o errore Git^).
    goto :END_ERR
)
echo [INFO] Branch attivo: %CUR_BRANCH%

echo [INFO] Aggiornamento riferimenti e tag da GitHub ^(git fetch --all --tags^) ...
"%GIT_EXE%" fetch --all --tags
if errorlevel 1 (
    echo [ERRORE] Impossibile contattare GitHub. Controlla la rete o il login Git.
    goto :END_ERR
)

REM Verifica modifiche locali non salvate prima del pull (controlla anche errorlevel di git status)
set "STATUS_TMP=%TEMP%\archivio_git_status_%RANDOM%.tmp"
"%GIT_EXE%" status --porcelain >"%STATUS_TMP%" 2>&1
if errorlevel 1 (
    echo [ERRORE] git status non riuscito.
    if exist "%STATUS_TMP%" type "%STATUS_TMP%"
    if exist "%STATUS_TMP%" del /q "%STATUS_TMP%" >nul 2>&1
    goto :END_ERR
)
set "DIRTY="
for %%F in ("%STATUS_TMP%") do if %%~zF GTR 0 set "DIRTY=1"
if exist "%STATUS_TMP%" del /q "%STATUS_TMP%" >nul 2>&1
if defined DIRTY goto :LOCAL_DIRTY

echo [INFO] Scaricamento ultimi aggiornamenti su %CUR_BRANCH% ...
"%GIT_EXE%" pull --ff-only origin %CUR_BRANCH%
if errorlevel 1 (
    echo [ATTENZIONE] git pull --ff-only non riuscito - forse i branch divergono.
    echo              Chiedi ad Antigravity di verificare git status e allineare il branch.
    goto :END_ERR
)
goto :AFTER_PULL

:LOCAL_DIRTY
echo.
echo [ATTENZIONE] Ci sono modifiche locali non salvate su questo PC!
"%GIT_EXE%" status -s
echo.
echo Non eseguo git pull automatico per non rischiare conflitti.
echo Chiedi ad Antigravity: "Controlla git status e allineami senza perdere modifiche".
goto :END_ERR

:AFTER_PULL
if not exist "%CD%\.venv\Scripts\python.exe" (
    echo.
    echo [ATTENZIONE] Ambiente .venv non trovato! Lancia prima: dev\prepara_postazione.bat
    goto :END_ERR
)

set "VENV_PY=%CD%\.venv\Scripts\python.exe"
"%VENV_PY%" -c "import sys" >nul 2>&1
if errorlevel 1 (
    echo [ERRORE] L'interprete Python in .venv non e' funzionante. Lancia: dev\prepara_postazione.bat
    goto :END_ERR
)

REM 1. Confronto automatico versioni software + governance globale con l'altro PC
if not exist "%CD%\dev\check_ambiente.py" (
    echo [ERRORE] Script obbligatorio dev\check_ambiente.py mancante!
    goto :END_ERR
)
set "ENV_RC=0"
"%VENV_PY%" "%CD%\dev\check_ambiente.py" --verifica --interattivo
set "ENV_RC=%ERRORLEVEL%"
if "%ENV_RC%"=="0" goto :AFTER_CHECK_ENV
if "%ENV_RC%"=="10" goto :WARN_SOFTWARE
if "%ENV_RC%"=="15" goto :ERR_GOVERNANCE
if "%ENV_RC%"=="20" goto :PYTHON_UPGRADED
if "%ENV_RC%"=="25" goto :ERR_PRECOMMIT
echo.
echo [ERRORE] check_ambiente.py ha restituito un codice di errore inatteso: %ENV_RC%
goto :END_ERR

:WARN_SOFTWARE
echo.
echo [AVVISO] Alcuni programmi Windows sono rimasti indietro ^(exit 10^). Procedo con prudenza.
goto :AFTER_CHECK_ENV

:ERR_GOVERNANCE
echo.
echo [BLOCCO GOVERNANCE] GLOBAL_GEMINI.md locale diverso, mancante, piu' recente o non leggibile!
echo                     Esegui prima backup .bak e copia SOLO dopo AUTORIZZO.
goto :END_ERR

:ERR_PRECOMMIT
echo.
echo [BLOCCO PRE-COMMIT] Controllo automatico pre-commit non attivo ^(exit 25^)!
echo                     Rimedio: python dev/controllo_commit.py --installa ^(simulazione^)
echo                              python dev/controllo_commit.py --installa --write
goto :END_ERR

:PYTHON_UPGRADED
echo.
echo [AZIONE RICHIESTA] Python e' stato appena aggiornato!
echo                    Chiudi questa finestra, riaprila e lancia:
echo                    dev\prepara_postazione.bat
goto :END_OK_PAUSE

:AFTER_CHECK_ENV

REM 2. Allineamento automatico delle librerie Python in .venv (app + dev)
echo.
echo [INFO] Allineamento automatico librerie in .venv ...
call :INSTALL_APP_DEPS
if errorlevel 1 goto :END_ERR
call :INSTALL_DEV_DEPS
if errorlevel 1 goto :END_ERR

echo [INFO] Test rapidi di integrita' ...
"%VENV_PY%" -m pytest -q
if errorlevel 1 (
    echo [ERRORE] Test falliti dopo l'allineamento!
    goto :END_ERR
)

echo.
echo ====================================================================
echo   [OK] PC ALLINEATO E PRONTO PER LAVORARE!
echo   Ultima modifica:
"%GIT_EXE%" log -n 1 --oneline
echo.
echo   Apri una chat nuova in Antigravity su questa cartella e scrivi solo:
echo   APRI SESSIONE
echo   ^(legge in automatico GEMINI.md e STATO_CORRENTE.md^)
if exist "%CD%\STATO_CORRENTE.md" echo   [OK] Lavagna STATO_CORRENTE.md pronta per la ripresa automatica.
if not exist "%CD%\STATO_CORRENTE.md" echo   [AVVISO] STATO_CORRENTE.md non trovato.
echo ====================================================================

:END_OK_PAUSE
if /I not "%~1"=="--nopause" pause
exit /b 0

:FIND_GIT_FALLBACK
if exist "C:\Program Files\Git\cmd\git.exe" (
    set "GIT_EXE=C:\Program Files\Git\cmd\git.exe"
    exit /b 0
)
if exist "C:\Program Files (x86)\Git\cmd\git.exe" (
    set "GIT_EXE=C:\Program Files (x86)\Git\cmd\git.exe"
    exit /b 0
)
if exist "%LOCALAPPDATA%\Programs\Git\cmd\git.exe" (
    set "GIT_EXE=%LOCALAPPDATA%\Programs\Git\cmd\git.exe"
    exit /b 0
)
echo [ERRORE] Git non trovato.
set "GIT_EXE="
exit /b 1

:INSTALL_APP_DEPS
if not exist "%CD%\requirements.lock.txt" goto :INSTALL_APP_MISSING
"%VENV_PY%" -m pip install -r "%CD%\requirements.lock.txt" --quiet
if not errorlevel 1 exit /b 0
echo [ERRORE] Installazione da requirements.lock.txt fallita! Fallback automatico disattivato.
echo          Verifica versione Python o allinea il lockfile prima di riprendere.
exit /b 1
:INSTALL_APP_MISSING
echo [AVVISO] requirements.lock.txt assente - uso requirements.txt.
"%VENV_PY%" -m pip install -r "%CD%\requirements.txt" --quiet
if errorlevel 1 (
    echo [ERRORE] Installazione dipendenze applicative fallita.
    exit /b 1
)
exit /b 0

:INSTALL_DEV_DEPS
if not exist "%CD%\dev\requirements-dev.lock.txt" goto :INSTALL_DEV_MISSING
"%VENV_PY%" -m pip install -r "%CD%\dev\requirements-dev.lock.txt" --quiet
if not errorlevel 1 exit /b 0
echo [ERRORE] Installazione da dev\requirements-dev.lock.txt fallita! Fallback automatico disattivato.
echo          Verifica versione Python o allinea il lockfile prima di riprendere.
exit /b 1
:INSTALL_DEV_MISSING
echo [AVVISO] dev\requirements-dev.lock.txt assente - uso dev\requirements-dev.txt.
"%VENV_PY%" -m pip install -r "%CD%\dev\requirements-dev.txt" --quiet
if errorlevel 1 (
    echo [ERRORE] Installazione dipendenze dev fallita.
    exit /b 1
)
exit /b 0

:END_ERR
echo.
echo [BLOCCO] PC NON PRONTO - verifica i messaggi sopra prima di lavorare.
if /I not "%~1"=="--nopause" pause
exit /b 1
