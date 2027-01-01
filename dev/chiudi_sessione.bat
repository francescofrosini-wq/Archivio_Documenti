@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
title Chiudi Sessione - Archivio Documenti Pro

echo ====================================================================
echo   CHIUDI SESSIONE - CONTROLLO PRIMA DI CAMBIARE PC
echo   Cartella attiva: "%CD%"
echo ====================================================================
echo.

set "GIT_EXE=git"
where git >nul 2>&1
if errorlevel 1 call :FIND_GIT_FALLBACK
if "%GIT_EXE%"=="" goto :END_ERR

set "VENV_PY=%CD%\.venv\Scripts\python.exe"
set "VENV_RUFF=%CD%\.venv\Scripts\ruff.exe"
set "TESTS_OK=0"
set "SECRETS_OK=1"
set "GOV_OK=1"
set "HAS_CRITICAL_ERR=0"

if not exist "%VENV_PY%" (
    echo [ERRORE] Ambiente .venv non trovato! Lancia prima: dev\prepara_postazione.bat
    set "HAS_CRITICAL_ERR=1"
    goto :GIT_SUMMARY
)
"%VENV_PY%" -c "import sys" >nul 2>&1
if errorlevel 1 (
    echo [ERRORE] L'interprete Python in .venv non e' funzionante.
    set "HAS_CRITICAL_ERR=1"
    goto :GIT_SUMMARY
)

if not exist "%CD%\dev\check_ambiente.py" (
    echo [ERRORE] Script obbligatorio dev\check_ambiente.py mancante!
    set "SECRETS_OK=0"
    set "GOV_OK=0"
    set "HAS_CRITICAL_ERR=1"
    goto :SKIP_POST_CHECKS
)
call :RUN_SECRET_CHECK
if "%SECRETS_OK%"=="0" goto :SKIP_POST_CHECKS
call :RUN_GOV_CHECK
if "%GOV_OK%"=="0" goto :SKIP_POST_CHECKS
:SKIP_GOV_SECRETS
call :RUN_TESTS
if exist "%VENV_RUFF%" call :RUN_RUFF
if not exist "%VENV_RUFF%" call :MISSING_RUFF
if exist "%CD%\dev\check_frontend_js.py" call :RUN_JS_CHECK

REM Aggiornamento automatico registro tempi, risorse Gemini, crescita e costi
if exist "%CD%\dev\report_tempi_risorse.py" call :RUN_TEMPI_REPORT

REM Verifica automatica moduli, dipendenze AST, compatibilita e CVE per modulo
if exist "%CD%\dev\verifica_moduli.py" call :RUN_VERIFICA_MODULI

REM Salva snapshot, backup serale Cassaforte e cruscotto solo se TUTTI i gate critici sono verdi
if "%SECRETS_OK%"=="0" goto :SKIP_POST_CHECKS
if "%GOV_OK%"=="0" goto :SKIP_POST_CHECKS
if "%TESTS_OK%"=="0" goto :SKIP_POST_CHECKS
if "%HAS_CRITICAL_ERR%"=="1" goto :SKIP_POST_CHECKS
call :RUN_ENV_SNAPSHOT
if exist "%CD%\dev\backup_cassaforte.py" call :RUN_BACKUP_SERALE
call :RUN_BACKOFFICE_CRUSCOTTO
goto :GIT_SUMMARY

:SKIP_POST_CHECKS
echo.
echo [BLOCCO] Arresto controlli/scritture/rete per mancato superamento dei gate critici.

:GIT_SUMMARY
echo.
echo [INFO] Stato Git locale:
set "CUR_BRANCH="
for /f "delims=" %%b in ('"%GIT_EXE%" branch --show-current 2^>nul') do set "CUR_BRANCH=%%b"
if "%CUR_BRANCH%"=="" echo        Branch attivo: ^(detached HEAD o errore Git^)
if not "%CUR_BRANCH%"=="" echo        Branch attivo: %CUR_BRANCH%
"%GIT_EXE%" status -s

echo.
echo [INFO] Commit locali ancora da caricare su GitHub:
"%GIT_EXE%" log @{u}..HEAD --oneline
if errorlevel 1 echo        [AVVISO] Nessun branch remoto upstream configurato ^(oppure errore git log^).

echo.
echo ====================================================================
echo   CHECKLIST PRIMA DI SPEGNERE / CAMBIARE PC:
echo   1. Se hai lavorato sui dati aziendali reali nell'app:
echo      Impostazioni e Sync -^> Esporta / Invia aggiornamenti ^(attendi Dropbox^).
echo   2. Se sopra compaiono file modificati o commit non caricati:
echo      chiedi ad Antigravity di fare commit e push su GitHub.
echo   3. In chat scrivi: CHIUDI SESSIONE
echo      ^(aggiorna Passaggio PC in STATO_CORRENTE.md e verifica quote/ricerche^).
echo   4. Sull'altro PC lancia: dev\inizia_sessione.bat
echo      ^(rileva software, librerie e versione GLOBAL_GEMINI.md!^)
echo ====================================================================
if "%SECRETS_OK%"=="0" goto :END_ERR
if "%GOV_OK%"=="0" goto :END_ERR
if "%TESTS_OK%"=="0" goto :END_ERR
if "%HAS_CRITICAL_ERR%"=="1" goto :END_ERR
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

:RUN_SECRET_CHECK
echo [INFO] Controllo anti-segreti nella cartella codice ...
"%VENV_PY%" "%CD%\dev\check_ambiente.py" --controllo-segreti
if errorlevel 1 (
    echo [BLOCCO SICUREZZA] Controllo anti-segreti fallito! NON fare commit/push/backup.
    set "SECRETS_OK=0"
    set "HAS_CRITICAL_ERR=1"
)
exit /b 0

:RUN_GOV_CHECK
echo.
echo [INFO] Verifica allineamento governance globale e ambiente ...
"%VENV_PY%" "%CD%\dev\check_ambiente.py" --verifica
set "ENV_RC=%ERRORLEVEL%"
if "%ENV_RC%"=="0" exit /b 0
if "%ENV_RC%"=="10" (
    echo [AVVISO] Alcuni programmi Windows risultano indietro ^(exit 10^).
    exit /b 0
)
if "%ENV_RC%"=="20" (
    echo [AVVISO] Python aggiornato rilevato ^(exit 20^).
    exit /b 0
)
echo [BLOCCO GOVERNANCE] check_ambiente.py --verifica ha restituito codice %ENV_RC%!
set "GOV_OK=0"
set "HAS_CRITICAL_ERR=1"
exit /b 0

:RUN_TESTS
echo.
echo [INFO] Esecuzione test automatici prima di chiudere ...
"%VENV_PY%" -m pytest -q
if errorlevel 1 (
    echo [ATTENZIONE] Alcuni test sono falliti! Sistema prima di fare push.
    set "HAS_CRITICAL_ERR=1"
    exit /b 0
)
echo [OK] Test automatici verdi.
set "TESTS_OK=1"
exit /b 0

:RUN_RUFF
echo.
echo [INFO] Controllo Ruff ...
"%VENV_RUFF%" check .
if errorlevel 1 (
    echo [ERRORE] Ruff ha segnalato problemi.
    set "HAS_CRITICAL_ERR=1"
    exit /b 0
)
echo [OK] Ruff pulito.
exit /b 0

:MISSING_RUFF
echo [ERRORE] Ruff non trovato in .venv!
set "HAS_CRITICAL_ERR=1"
exit /b 0

:RUN_JS_CHECK
echo.
echo [INFO] Controllo sintassi Frontend JS ...
"%VENV_PY%" "%CD%\dev\check_frontend_js.py"
if errorlevel 1 (
    echo [ERRORE] Controllo sintassi JS fallito.
    set "HAS_CRITICAL_ERR=1"
)
exit /b 0

:RUN_TEMPI_REPORT
"%VENV_PY%" "%CD%\dev\report_tempi_risorse.py"
if errorlevel 1 (
    echo [AVVISO] report_tempi_risorse.py ha restituito un errore.
    set "HAS_CRITICAL_ERR=1"
)
exit /b 0

:RUN_VERIFICA_MODULI
"%VENV_PY%" "%CD%\dev\verifica_moduli.py" --with-audit
if errorlevel 1 (
    echo [ERRORE] verifica_moduli.py --with-audit ha segnalato errori o vulnerabilita'.
    set "HAS_CRITICAL_ERR=1"
)
exit /b 0

:RUN_ENV_SNAPSHOT
if not exist "%CD%\dev\check_ambiente.py" (
    echo [ERRORE] Script obbligatorio dev\check_ambiente.py mancante!
    set "HAS_CRITICAL_ERR=1"
    exit /b 1
)
echo.
echo [INFO] Aggiornamento fotografia versioni e lockfile per l'altro PC ...
"%VENV_PY%" "%CD%\dev\check_ambiente.py" --snapshot --aggiorna-lock
if errorlevel 1 (
    echo [ERRORE] Aggiornamento snapshot/lockfile fallito.
    set "HAS_CRITICAL_ERR=1"
)
exit /b 0

:RUN_BACKUP_SERALE
"%VENV_PY%" "%CD%\dev\backup_cassaforte.py" --serale
if errorlevel 1 (
    echo [ERRORE] Backup serale Cassaforte fallito.
    set "HAS_CRITICAL_ERR=1"
)
exit /b 0

:RUN_BACKOFFICE_CRUSCOTTO
set "BO_SCRIPT="
if defined BACKOFFICE_CRUSCOTTO set "BO_SCRIPT=%BACKOFFICE_CRUSCOTTO:"=%"
if not defined BO_SCRIPT set "BO_SCRIPT=%CD%\..\Archivio_BackOffice\ui\genera_cruscotto.py"
if not exist "%BO_SCRIPT%" exit /b 0
"%VENV_PY%" -c "import pathlib, sys; p = pathlib.Path(sys.argv[1]).resolve(); root_parent = pathlib.Path(sys.argv[2]).resolve().parent; sys.exit(0 if p.is_file() and p.is_relative_to(root_parent) else 1)" "%BO_SCRIPT%" "%CD%"
if errorlevel 1 goto :BLOCK_BO_SCRIPT
"%VENV_PY%" "%BO_SCRIPT%" --quiet
if errorlevel 1 (
    echo [AVVISO] Aggiornamento cruscotto BackOffice fallito.
)
exit /b 0

:BLOCK_BO_SCRIPT
echo [BLOCCO] BACKOFFICE_CRUSCOTTO fuori dalla cartella padre del repository: %BO_SCRIPT%
set "HAS_CRITICAL_ERR=1"
exit /b 0

:END_ERR
if /I not "%~1"=="--nopause" pause
exit /b 1
