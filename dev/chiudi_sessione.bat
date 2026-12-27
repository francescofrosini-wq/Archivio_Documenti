@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
title Chiudi Sessione - Archivio Documenti Pro

echo ====================================================================
echo   CHIUDI SESSIONE - CONTROLLO PRIMA DI CAMBIARE PC
echo   Cartella attiva: %CD%
echo ====================================================================
echo.

set "GIT_EXE=git"
where git >nul 2>&1
if errorlevel 1 call :FIND_GIT_FALLBACK
if "%GIT_EXE%"=="" goto :END_ERR

set "VENV_PY=%CD%\.venv\Scripts\python.exe"
set "VENV_RUFF=%CD%\.venv\Scripts\ruff.exe"
set "TESTS_OK=0"

if exist "%VENV_PY%" call :RUN_TESTS
if exist "%VENV_RUFF%" call :RUN_RUFF
if exist "%CD%\dev\check_frontend_js.py" call :RUN_JS_CHECK
if exist "%CD%\dev\check_ambiente.py" call :RUN_SECRET_CHECK

REM Aggiornamento automatico registro tempi, risorse Gemini, crescita e costi
if exist "%CD%\dev\report_tempi_risorse.py" "%VENV_PY%" "%CD%\dev\report_tempi_risorse.py"

REM Verifica automatica moduli, dipendenze AST, compatibilita e CVE per modulo (un solo pip-audit!)
if exist "%CD%\dev\verifica_moduli.py" "%VENV_PY%" "%CD%\dev\verifica_moduli.py" --with-audit

REM Salva fotografia versioni ambiente e lockfile aggiornati (app + dev) solo a test verdi
if "%TESTS_OK%"=="1" call :RUN_ENV_SNAPSHOT

REM Aggiornamento rapido serale Cassaforte Dropbox Business (bundle verificati + 2o specchio Git se attivo)
if exist "%CD%\dev\backup_cassaforte.py" "%VENV_PY%" "%CD%\dev\backup_cassaforte.py" --serale

REM Aggiornamento automatico Cruscotto Unificato BackOffice (se presente in C:\Sviluppo\Archivio_BackOffice)
if exist "C:\Sviluppo\Archivio_BackOffice\ui\genera_cruscotto.py" "%VENV_PY%" "C:\Sviluppo\Archivio_BackOffice\ui\genera_cruscotto.py" --quiet

echo.
echo [INFO] Stato Git locale:
for /f "delims=" %%b in ('"%GIT_EXE%" branch --show-current') do echo        Branch attivo: %%b
"%GIT_EXE%" status -s

echo.
echo [INFO] Commit locali ancora da caricare su GitHub:
"%GIT_EXE%" log @{u}..HEAD --oneline 2>nul

echo.
echo ====================================================================
echo   CHECKLIST PRIMA DI SPEGNERE / CAMBIARE PC:
echo   1. Se hai lavorato sui dati aziendali reali nell'app:
echo      Impostazioni e Sync -^> Esporta verso Sync ^(attendi Dropbox Business^).
echo   2. Se sopra compaiono file modificati o commit non caricati:
echo      chiedi ad Antigravity di fare commit e push su GitHub.
echo   3. Sull'altro PC lancia: dev\inizia_sessione.bat
echo      ^(rileva automaticamente software e librerie aggiornati qui!^)
echo ====================================================================
if /I not "%~1"=="--nopause" pause
exit /b 0

:FIND_GIT_FALLBACK
if exist "C:\Program Files\Git\cmd\git.exe" (
    set "GIT_EXE=C:\Program Files\Git\cmd\git.exe"
) else (
    echo [ERRORE] Git non trovato.
    set "GIT_EXE="
)
exit /b 0

:RUN_TESTS
echo [INFO] Esecuzione test automatici prima di chiudere ...
"%VENV_PY%" -m unittest discover -s tests -p "test_*.py"
if errorlevel 1 (
    echo [ATTENZIONE] Alcuni test sono falliti! Sistema prima di fare push.
) else (
    echo [OK] Test automatici verdi.
    set "TESTS_OK=1"
)
exit /b 0

:RUN_RUFF
echo.
echo [INFO] Controllo Ruff ...
"%VENV_RUFF%" check .
if not errorlevel 1 echo [OK] Ruff pulito.
exit /b 0

:RUN_JS_CHECK
echo.
echo [INFO] Controllo sintassi Frontend JS ...
"%VENV_PY%" "%CD%\dev\check_frontend_js.py"
exit /b 0

:RUN_SECRET_CHECK
echo.
echo [INFO] Controllo anti-segreti nella cartella codice ...
"%VENV_PY%" "%CD%\dev\check_ambiente.py" --controllo-segreti
exit /b 0

:RUN_ENV_SNAPSHOT
if not exist "%CD%\dev\check_ambiente.py" exit /b 0
echo.
echo [INFO] Aggiornamento fotografia versioni e lockfile per l'altro PC ...
"%VENV_PY%" "%CD%\dev\check_ambiente.py" --snapshot --aggiorna-lock
exit /b 0

:END_ERR
if /I not "%~1"=="--nopause" pause
exit /b 1
